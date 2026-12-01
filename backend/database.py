"""SQLite persistence layer, CRUD operations, dynamic analytics, and dataset seeding."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

import pandas as pd

from backend.predictor import NoShowPredictor
from ml.dataset import read_raw_hospital_csv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "backend" / "hospital_platform.db"
DEFAULT_CSV_PATH = PROJECT_ROOT / "data" / "hospital_records.csv"

DEPARTMENTS = [
    "General Medicine",
    "Cardiology",
    "Endocrinology",
    "Pediatrics",
    "Rehabilitation",
    "Outpatient Clinic",
]


@contextmanager
def get_connection(db_path: Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_name TEXT NOT NULL,
                patient_code TEXT NOT NULL,
                gender TEXT NOT NULL,
                age INTEGER NOT NULL,
                neighbourhood TEXT NOT NULL,
                department TEXT NOT NULL,
                scheduled_day TEXT NOT NULL,
                appointment_day TEXT NOT NULL,
                scholarship INTEGER NOT NULL DEFAULT 0,
                hypertension INTEGER NOT NULL DEFAULT 0,
                diabetes INTEGER NOT NULL DEFAULT 0,
                alcoholism INTEGER NOT NULL DEFAULT 0,
                handicap INTEGER NOT NULL DEFAULT 0,
                sms_received INTEGER NOT NULL DEFAULT 0,
                consultation_fee REAL NOT NULL DEFAULT 150.0,
                status TEXT NOT NULL DEFAULT 'Scheduled',
                no_show_probability REAL NOT NULL,
                risk_category TEXT NOT NULL,
                revenue_at_risk REAL NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_id INTEGER NOT NULL,
                patient_code TEXT NOT NULL,
                patient_name TEXT NOT NULL,
                channel TEXT NOT NULL DEFAULT 'In-App',
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                risk_category_at_send TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Unread',
                patient_response TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                acknowledged_at TEXT,
                FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_appointments_patient_code ON appointments(patient_code);
            CREATE INDEX IF NOT EXISTS idx_appointments_status ON appointments(status);
            CREATE INDEX IF NOT EXISTS idx_appointments_risk ON appointments(risk_category);
            CREATE INDEX IF NOT EXISTS idx_reminders_appt_id ON reminders(appointment_id);
            CREATE INDEX IF NOT EXISTS idx_reminders_patient_code ON reminders(patient_code);
            """
        )


def compute_effective_revenue_at_risk(
    status: str, consultation_fee: float, no_show_probability: float
) -> float:
    if status in ("Completed", "Cancelled"):
        return 0.0
    if status == "No-Show":
        return round(float(consultation_fee), 2)
    return round(float(consultation_fee) * float(no_show_probability), 2)


def _derive_department_and_fee(row: pd.Series) -> tuple[str, float]:
    age = int(row["Age"])
    hyp = int(row["Hipertension"])
    diab = int(row["Diabetes"])
    hand = int(row["Handcap"])

    if hyp == 1:
        return "Cardiology", 185.0
    if diab == 1:
        return "Endocrinology", 175.0
    if age <= 14:
        return "Pediatrics", 140.0
    if hand > 0:
        return "Rehabilitation", 165.0
    if int(row["Scholarship"]) == 1:
        return "Outpatient Clinic", 120.0
    return "General Medicine", 150.0


def seed_database_from_csv(
    predictor: NoShowPredictor,
    db_path: Path = DEFAULT_DB_PATH,
    csv_path: Path = DEFAULT_CSV_PATH,
    sample_size: int = 120,
    force: bool = False,
) -> int:
    """Seed SQLite with real medical records from hospital_records.csv scored by the ML model."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        existing_count = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
        if existing_count > 0 and not force:
            return 0
        if force:
            conn.execute("DELETE FROM reminders;")
            conn.execute("DELETE FROM appointments;")

        df = read_raw_hospital_csv(csv_path)
        sched_dt = pd.to_datetime(df["ScheduledDay"], errors="coerce", utc=True).dt.tz_localize(None)
        appt_dt = pd.to_datetime(df["AppointmentDay"], errors="coerce", utc=True).dt.tz_localize(None)
        lead_days = (appt_dt.dt.normalize() - sched_dt.dt.normalize()).dt.days
        valid = (
            sched_dt.notna()
            & appt_dt.notna()
            & (lead_days >= 0)
            & (df["Age"] >= 0)
            & (df["Age"] <= 115)
            & df["No-show"].isin(["Yes", "No"])
        )
        df = df.loc[valid].copy()
        df["_sched_dt"] = sched_dt.loc[valid]
        df["_appt_dt"] = appt_dt.loc[valid]

        # Deterministic stratified sample by No-show outcome so both outcomes & risk tiers appear naturally
        yes_sample = df[df["No-show"] == "Yes"].sample(
            n=min(36, int((df["No-show"] == "Yes").sum())), random_state=42
        )
        no_sample = df[df["No-show"] == "No"].sample(
            n=min(sample_size - len(yes_sample), int((df["No-show"] == "No").sum())), random_state=42
        )
        sampled = pd.concat([yes_sample, no_sample]).sample(frac=1.0, random_state=42).reset_index(drop=True)

        today_norm = pd.Timestamp(datetime.now(timezone.utc).date())
        now_iso = datetime.now(timezone.utc).isoformat()

        prepared_rows: list[dict[str, Any]] = []
        for idx, row in sampled.iterrows():
            orig_appt = row["_appt_dt"].normalize()
            orig_sched = row["_sched_dt"]
            lead_delta_days = int((orig_appt - orig_sched.normalize()).days)

            # Shift in exact multiples of 7 days to preserve day-of-week features identically
            # First 30 records are placed in the past week (completed / actual no-show outcomes),
            # remaining 90 records are placed in today .. +14 days (upcoming active schedule).
            target_offset_days = (-7 + (idx % 7)) if idx < 30 else (idx % 14)
            approx_target_appt = today_norm + timedelta(days=target_offset_days)
            days_diff = (approx_target_appt - orig_appt).days
            weeks_shift = round(days_diff / 7) * 7

            shifted_appt = orig_appt + timedelta(days=weeks_shift)
            shifted_sched = orig_sched + timedelta(days=weeks_shift)

            dept, fee = _derive_department_and_fee(row)
            patient_code = f"PT-{1001 + idx}"
            patient_name = f"Patient {patient_code}"

            if idx < 30:
                status = "No-Show" if row["No-show"] == "Yes" else "Completed"
            else:
                status = "Confirmed" if (int(row["SMS_received"]) == 1 and lead_delta_days <= 2) else "Scheduled"

            prepared_rows.append(
                {
                    "patient_name": patient_name,
                    "patient_code": patient_code,
                    "gender": str(row["Gender"]).strip().upper(),
                    "age": int(row["Age"]),
                    "neighbourhood": str(row["Neighbourhood"]).strip().upper(),
                    "department": dept,
                    "scheduled_day": shifted_sched.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "appointment_day": shifted_appt.strftime("%Y-%m-%d"),
                    "scholarship": int(row["Scholarship"]),
                    "hypertension": int(row["Hipertension"]),
                    "diabetes": int(row["Diabetes"]),
                    "alcoholism": int(row["Alcoholism"]),
                    "handicap": int(row["Handcap"]),
                    "sms_received": int(row["SMS_received"]),
                    "consultation_fee": fee,
                    "status": status,
                    "notes": f"Imported from clinical record #{int(row['AppointmentID'])} (lead {lead_delta_days}d)",
                }
            )

        predictions = predictor.predict_batch(prepared_rows)

        inserted_high_risk: list[tuple[int, dict[str, Any], dict[str, Any]]] = []
        for row_data, pred in zip(prepared_rows, predictions):
            prob = pred["no_show_probability"]
            risk_cat = pred["risk_category"]
            rev_risk = compute_effective_revenue_at_risk(
                row_data["status"], row_data["consultation_fee"], prob
            )

            cursor = conn.execute(
                """
                INSERT INTO appointments (
                    patient_name, patient_code, gender, age, neighbourhood, department,
                    scheduled_day, appointment_day, scholarship, hypertension, diabetes,
                    alcoholism, handicap, sms_received, consultation_fee, status,
                    no_show_probability, risk_category, revenue_at_risk, notes,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row_data["patient_name"],
                    row_data["patient_code"],
                    row_data["gender"],
                    row_data["age"],
                    row_data["neighbourhood"],
                    row_data["department"],
                    row_data["scheduled_day"],
                    row_data["appointment_day"],
                    row_data["scholarship"],
                    row_data["hypertension"],
                    row_data["diabetes"],
                    row_data["alcoholism"],
                    row_data["handicap"],
                    row_data["sms_received"],
                    row_data["consultation_fee"],
                    row_data["status"],
                    prob,
                    risk_cat,
                    rev_risk,
                    row_data["notes"],
                    now_iso,
                    now_iso,
                ),
            )
            appt_id = int(cursor.lastrowid)
            if row_data["status"] == "Scheduled" and risk_cat == "High":
                inserted_high_risk.append((appt_id, row_data, pred))

        # Auto-create initial in-app reminders for up to 12 upcoming High-risk appointments
        for appt_id, row_data, pred in inserted_high_risk[:12]:
            conn.execute(
                """
                INSERT INTO reminders (
                    appointment_id, patient_code, patient_name, channel, title, message,
                    risk_category_at_send, status, patient_response, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    appt_id,
                    row_data["patient_code"],
                    row_data["patient_name"],
                    "In-App",
                    f"Upcoming {row_data['department']} Appointment Reminder",
                    (
                        f"Your {row_data['department']} visit is scheduled for {row_data['appointment_day']}. "
                        f"Please confirm attendance or reschedule early so another patient can be accommodated."
                    ),
                    pred["risk_category"],
                    "Unread",
                    "",
                    now_iso,
                ),
            )

        conn.commit()
        return len(prepared_rows)


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def list_appointments(
    db_path: Path = DEFAULT_DB_PATH,
    search: Optional[str] = None,
    risk_category: Optional[str] = None,
    status: Optional[str] = None,
    neighbourhood: Optional[str] = None,
    patient_code: Optional[str] = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM appointments WHERE 1=1"
    params: list[Any] = []

    if search:
        like = f"%{search.strip()}%"
        query += " AND (patient_name LIKE ? OR patient_code LIKE ? OR neighbourhood LIKE ? OR department LIKE ?)"
        params.extend([like, like, like, like])
    if risk_category and risk_category != "All":
        query += " AND risk_category = ?"
        params.append(risk_category)
    if status and status != "All":
        query += " AND status = ?"
        params.append(status)
    if neighbourhood and neighbourhood != "All":
        query += " AND neighbourhood = ?"
        params.append(neighbourhood.upper())
    if patient_code:
        query += " AND patient_code = ?"
        params.append(patient_code.strip())

    query += " ORDER BY appointment_day ASC, no_show_probability DESC, id DESC LIMIT ?"
    params.append(limit)

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_appointment_by_id(appt_id: int, db_path: Path = DEFAULT_DB_PATH) -> Optional[dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM appointments WHERE id = ?", (appt_id,)).fetchone()
    return _row_to_dict(row) if row else None


def create_appointment(
    payload: dict[str, Any],
    predictor: NoShowPredictor,
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    scheduled_day = payload.get("scheduled_day") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    neighbourhood = str(payload["neighbourhood"]).strip().upper()
    gender = str(payload.get("gender", "F")).strip().upper()

    with get_connection(db_path) as conn:
        if not payload.get("patient_code"):
            next_num = conn.execute("SELECT COALESCE(MAX(id), 0) + 1001 FROM appointments").fetchone()[0]
            patient_code = f"PT-{next_num}"
        else:
            patient_code = str(payload["patient_code"]).strip().upper()

        pred = predictor.predict_one(
            {
                "gender": gender,
                "age": payload["age"],
                "neighbourhood": neighbourhood,
                "scheduled_day": scheduled_day,
                "appointment_day": payload["appointment_day"],
                "scholarship": payload.get("scholarship", 0),
                "hypertension": payload.get("hypertension", 0),
                "diabetes": payload.get("diabetes", 0),
                "alcoholism": payload.get("alcoholism", 0),
                "handicap": payload.get("handicap", 0),
                "sms_received": payload.get("sms_received", 0),
                "consultation_fee": payload.get("consultation_fee", 150.0),
            }
        )

        status = payload.get("status", "Scheduled")
        fee = float(payload.get("consultation_fee", 150.0))
        prob = pred["no_show_probability"]
        risk_cat = pred["risk_category"]
        rev_risk = compute_effective_revenue_at_risk(status, fee, prob)

        cursor = conn.execute(
            """
            INSERT INTO appointments (
                patient_name, patient_code, gender, age, neighbourhood, department,
                scheduled_day, appointment_day, scholarship, hypertension, diabetes,
                alcoholism, handicap, sms_received, consultation_fee, status,
                no_show_probability, risk_category, revenue_at_risk, notes,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["patient_name"].strip(),
                patient_code,
                gender,
                int(payload["age"]),
                neighbourhood,
                payload.get("department", "General Medicine").strip(),
                scheduled_day,
                payload["appointment_day"],
                int(payload.get("scholarship", 0)),
                int(payload.get("hypertension", 0)),
                int(payload.get("diabetes", 0)),
                int(payload.get("alcoholism", 0)),
                int(payload.get("handicap", 0)),
                int(payload.get("sms_received", 0)),
                fee,
                status,
                prob,
                risk_cat,
                rev_risk,
                payload.get("notes", ""),
                now_iso,
                now_iso,
            ),
        )
        appt_id = int(cursor.lastrowid)

        if payload.get("auto_remind", True) and risk_cat == "High" and status in ("Scheduled", "Confirmed"):
            conn.execute(
                """
                INSERT INTO reminders (
                    appointment_id, patient_code, patient_name, channel, title, message,
                    risk_category_at_send, status, patient_response, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    appt_id,
                    patient_code,
                    payload["patient_name"].strip(),
                    "In-App",
                    f"Action Required: Confirm {payload.get('department', 'Clinic')} Visit",
                    (
                        f"Your appointment on {payload['appointment_day']} has been flagged for proactive "
                        f"confirmation (predicted no-show risk {round(prob * 100, 1)}%). Please confirm below."
                    ),
                    risk_cat,
                    "Unread",
                    "",
                    now_iso,
                ),
            )

        conn.commit()
        created = conn.execute("SELECT * FROM appointments WHERE id = ?", (appt_id,)).fetchone()
    return _row_to_dict(created)


def update_appointment(
    appt_id: int,
    updates: dict[str, Any],
    predictor: NoShowPredictor,
    db_path: Path = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    existing = get_appointment_by_id(appt_id, db_path)
    if not existing:
        return None

    merged = {**existing}
    for key, value in updates.items():
        if value is not None:
            if key in ("gender", "neighbourhood"):
                merged[key] = str(value).strip().upper()
            else:
                merged[key] = value

    pred = predictor.predict_one(
        {
            "gender": merged["gender"],
            "age": merged["age"],
            "neighbourhood": merged["neighbourhood"],
            "scheduled_day": merged["scheduled_day"],
            "appointment_day": merged["appointment_day"],
            "scholarship": merged["scholarship"],
            "hypertension": merged["hypertension"],
            "diabetes": merged["diabetes"],
            "alcoholism": merged["alcoholism"],
            "handicap": merged["handicap"],
            "sms_received": merged["sms_received"],
            "consultation_fee": merged["consultation_fee"],
        }
    )

    prob = pred["no_show_probability"]
    risk_cat = pred["risk_category"]
    rev_risk = compute_effective_revenue_at_risk(
        merged["status"], float(merged["consultation_fee"]), prob
    )
    now_iso = datetime.now(timezone.utc).isoformat()

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE appointments
            SET patient_name = ?, gender = ?, age = ?, neighbourhood = ?, department = ?,
                scheduled_day = ?, appointment_day = ?, scholarship = ?, hypertension = ?,
                diabetes = ?, alcoholism = ?, handicap = ?, sms_received = ?,
                consultation_fee = ?, status = ?, no_show_probability = ?,
                risk_category = ?, revenue_at_risk = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                merged["patient_name"],
                merged["gender"],
                int(merged["age"]),
                merged["neighbourhood"],
                merged["department"],
                merged["scheduled_day"],
                merged["appointment_day"],
                int(merged["scholarship"]),
                int(merged["hypertension"]),
                int(merged["diabetes"]),
                int(merged["alcoholism"]),
                int(merged["handicap"]),
                int(merged["sms_received"]),
                float(merged["consultation_fee"]),
                merged["status"],
                prob,
                risk_cat,
                rev_risk,
                merged["notes"],
                now_iso,
                appt_id,
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM appointments WHERE id = ?", (appt_id,)).fetchone()
    return _row_to_dict(updated)


def delete_appointment(appt_id: int, db_path: Path = DEFAULT_DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM appointments WHERE id = ?", (appt_id,))
        conn.commit()
        return cursor.rowcount > 0


def list_reminders(
    db_path: Path = DEFAULT_DB_PATH,
    patient_code: Optional[str] = None,
    status: Optional[str] = None,
    appointment_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    query = """
        SELECT r.*, a.appointment_day, a.department, a.no_show_probability,
               a.risk_category, a.revenue_at_risk, a.status AS appointment_status
        FROM reminders r
        JOIN appointments a ON r.appointment_id = a.id
        WHERE 1=1
    """
    params: list[Any] = []
    if patient_code:
        query += " AND r.patient_code = ?"
        params.append(patient_code.strip().upper())
    if status and status != "All":
        query += " AND r.status = ?"
        params.append(status)
    if appointment_id is not None:
        query += " AND r.appointment_id = ?"
        params.append(appointment_id)

    query += " ORDER BY r.created_at DESC, r.id DESC"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_dict(r) for r in rows]


def create_reminder(
    appointment_id: int,
    channel: str,
    title: Optional[str],
    message: Optional[str],
    predictor: NoShowPredictor,
    db_path: Path = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    appt = get_appointment_by_id(appointment_id, db_path)
    if not appt:
        return None

    now_iso = datetime.now(timezone.utc).isoformat()
    final_title = title or f"Appointment Reminder: {appt['department']} on {appt['appointment_day']}"
    final_message = message or (
        f"Hello {appt['patient_name']}, this is a {channel} reminder for your {appt['department']} "
        f"appointment on {appt['appointment_day']}. Please confirm attendance or reschedule if needed."
    )

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO reminders (
                appointment_id, patient_code, patient_name, channel, title, message,
                risk_category_at_send, status, patient_response, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Unread', '', ?)
            """,
            (
                appointment_id,
                appt["patient_code"],
                appt["patient_name"],
                channel,
                final_title,
                final_message,
                appt["risk_category"],
                now_iso,
            ),
        )
        reminder_id = int(cursor.lastrowid)
        conn.commit()

    # If sent over SMS, record sms_received=1 on the appointment and re-score with ML model
    if channel == "SMS" and int(appt["sms_received"]) == 0:
        update_appointment(appointment_id, {"sms_received": 1}, predictor, db_path)

    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT r.*, a.appointment_day, a.department, a.no_show_probability,
                   a.risk_category, a.revenue_at_risk, a.status AS appointment_status
            FROM reminders r
            JOIN appointments a ON r.appointment_id = a.id
            WHERE r.id = ?
            """,
            (reminder_id,),
        ).fetchone()
    return _row_to_dict(row)


def bulk_remind_high_risk(
    predictor: NoShowPredictor, db_path: Path = DEFAULT_DB_PATH
) -> dict[str, Any]:
    """Send in-app reminders to active High-risk appointments without an existing reminder."""
    with get_connection(db_path) as conn:
        targets = conn.execute(
            """
            SELECT a.*
            FROM appointments a
            WHERE a.risk_category = 'High'
              AND a.status IN ('Scheduled', 'Confirmed')
              AND NOT EXISTS (
                  SELECT 1 FROM reminders r WHERE r.appointment_id = a.id
              )
            """
        ).fetchall()

    created_count = 0
    for row in targets:
        res = create_reminder(
            appointment_id=int(row["id"]),
            channel="In-App",
            title=f"Priority Visit Confirmation ({row['department']})",
            message=(
                f"Your {row['department']} visit on {row['appointment_day']} is coming up. "
                f"Confirming helps us keep your care slot reserved."
            ),
            predictor=predictor,
            db_path=db_path,
        )
        if res:
            created_count += 1

    return {"reminders_sent": created_count}


def acknowledge_reminder(
    reminder_id: int,
    status: str,
    patient_response: Optional[str],
    predictor: NoShowPredictor,
    db_path: Path = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
        if not existing:
            return None

        response_val = patient_response or ("Confirmed Attendance" if status == "Acknowledged" else "")
        ack_time = now_iso if status == "Acknowledged" else existing["acknowledged_at"]
        conn.execute(
            """
            UPDATE reminders
            SET status = ?, patient_response = ?, acknowledged_at = ?
            WHERE id = ?
            """,
            (status, response_val, ack_time, reminder_id),
        )
        conn.commit()

        appt_id = int(existing["appointment_id"])

    # If patient confirmed attendance, transition appointment from Scheduled -> Confirmed
    if status == "Acknowledged" and response_val == "Confirmed Attendance":
        appt = get_appointment_by_id(appt_id, db_path)
        if appt and appt["status"] == "Scheduled":
            update_appointment(appt_id, {"status": "Confirmed"}, predictor, db_path)

    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT r.*, a.appointment_day, a.department, a.no_show_probability,
                   a.risk_category, a.revenue_at_risk, a.status AS appointment_status
            FROM reminders r
            JOIN appointments a ON r.appointment_id = a.id
            WHERE r.id = ?
            """,
            (reminder_id,),
        ).fetchone()
    return _row_to_dict(row)


def compute_dashboard_analytics(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Compute all dashboard KPIs and Plotly chart series directly from SQLite state."""
    with get_connection(db_path) as conn:
        appts = [dict(r) for r in conn.execute("SELECT * FROM appointments").fetchall()]
        reminders = [dict(r) for r in conn.execute("SELECT * FROM reminders").fetchall()]

    total_appointments = len(appts)
    active_appts = [a for a in appts if a["status"] in ("Scheduled", "Confirmed")]
    confirmed_appts = [a for a in appts if a["status"] == "Confirmed"]
    completed_appts = [a for a in appts if a["status"] == "Completed"]
    noshow_appts = [a for a in appts if a["status"] == "No-Show"]

    high_risk = [a for a in active_appts if a["risk_category"] == "High"]
    med_risk = [a for a in active_appts if a["risk_category"] == "Medium"]
    low_risk = [a for a in active_appts if a["risk_category"] == "Low"]

    avg_prob = (
        round(sum(a["no_show_probability"] for a in active_appts) / len(active_appts), 4)
        if active_appts
        else 0.0
    )

    total_scheduled_revenue = round(
        sum(a["consultation_fee"] for a in appts if a["status"] != "Cancelled"), 2
    )
    projected_revenue_at_risk = round(sum(a["revenue_at_risk"] for a in active_appts), 2)
    realized_noshow_loss = round(sum(a["consultation_fee"] for a in noshow_appts), 2)
    confirmed_revenue_protected = round(sum(a["consultation_fee"] for a in confirmed_appts), 2)

    unread_reminders = sum(1 for r in reminders if r["status"] == "Unread")
    acknowledged_reminders = sum(1 for r in reminders if r["status"] == "Acknowledged")

    # Risk tier breakdown (active appointments)
    risk_distribution = []
    for tier in ("Low", "Medium", "High"):
        subset = [a for a in active_appts if a["risk_category"] == tier]
        risk_distribution.append(
            {
                "risk_category": tier,
                "count": len(subset),
                "revenue_at_risk": round(sum(a["revenue_at_risk"] for a in subset), 2),
                "scheduled_revenue": round(sum(a["consultation_fee"] for a in subset), 2),
            }
        )

    # Status breakdown (all appointments)
    status_breakdown = []
    for st in ("Scheduled", "Confirmed", "Completed", "No-Show", "Cancelled"):
        subset = [a for a in appts if a["status"] == st]
        status_breakdown.append(
            {
                "status": st,
                "count": len(subset),
                "revenue": round(sum(a["consultation_fee"] for a in subset), 2),
            }
        )

    # Department breakdown (active + completed)
    dept_map: dict[str, dict[str, Any]] = {}
    for a in appts:
        if a["status"] == "Cancelled":
            continue
        dept = a["department"]
        entry = dept_map.setdefault(
            dept,
            {"department": dept, "count": 0, "total_fee": 0.0, "revenue_at_risk": 0.0, "prob_sum": 0.0},
        )
        entry["count"] += 1
        entry["total_fee"] += float(a["consultation_fee"])
        entry["revenue_at_risk"] += float(a["revenue_at_risk"])
        entry["prob_sum"] += float(a["no_show_probability"])

    department_breakdown = sorted(
        [
            {
                "department": d["department"],
                "count": d["count"],
                "total_revenue": round(d["total_fee"], 2),
                "revenue_at_risk": round(d["revenue_at_risk"], 2),
                "avg_probability": round(d["prob_sum"] / d["count"], 4) if d["count"] else 0.0,
            }
            for d in dept_map.values()
        ],
        key=lambda x: x["revenue_at_risk"],
        reverse=True,
    )

    # Neighbourhood hotspots (top 10 by revenue_at_risk)
    neigh_map: dict[str, dict[str, Any]] = {}
    for a in active_appts:
        n = a["neighbourhood"]
        entry = neigh_map.setdefault(
            n, {"neighbourhood": n, "count": 0, "revenue_at_risk": 0.0, "prob_sum": 0.0}
        )
        entry["count"] += 1
        entry["revenue_at_risk"] += float(a["revenue_at_risk"])
        entry["prob_sum"] += float(a["no_show_probability"])

    neighbourhood_hotspots = sorted(
        [
            {
                "neighbourhood": n["neighbourhood"],
                "count": n["count"],
                "revenue_at_risk": round(n["revenue_at_risk"], 2),
                "avg_probability": round(n["prob_sum"] / n["count"], 4) if n["count"] else 0.0,
            }
            for n in neigh_map.values()
        ],
        key=lambda x: x["revenue_at_risk"],
        reverse=True,
    )[:10]

    # Lead time analysis from actual DB records
    lead_buckets_order = ["Same Day (0d)", "1-3 Days", "4-7 Days", "8-14 Days", "15+ Days"]
    lead_map: dict[str, list[float]] = {b: [] for b in lead_buckets_order}
    for a in appts:
        try:
            lead = NoShowPredictor.compute_lead_days(a["scheduled_day"], a["appointment_day"])
        except ValueError:
            lead = 0
        if lead == 0:
            bucket = "Same Day (0d)"
        elif lead <= 3:
            bucket = "1-3 Days"
        elif lead <= 7:
            bucket = "4-7 Days"
        elif lead <= 14:
            bucket = "8-14 Days"
        else:
            bucket = "15+ Days"
        lead_map[bucket].append(float(a["no_show_probability"]))

    lead_time_analysis = [
        {
            "bucket": b,
            "count": len(probs),
            "avg_probability": round(sum(probs) / len(probs), 4) if probs else 0.0,
        }
        for b, probs in lead_map.items()
    ]

    # Distinct patient directory for Patient Portal selector
    patient_directory = sorted(
        {
            (a["patient_code"], a["patient_name"])
            for a in appts
        },
        key=lambda x: x[0],
    )

    return {
        "kpis": {
            "total_appointments": total_appointments,
            "active_appointments": len(active_appts),
            "completed_appointments": len(completed_appts),
            "noshow_appointments": len(noshow_appts),
            "high_risk_count": len(high_risk),
            "medium_risk_count": len(med_risk),
            "low_risk_count": len(low_risk),
            "avg_no_show_probability": avg_prob,
            "total_scheduled_revenue": total_scheduled_revenue,
            "projected_revenue_at_risk": projected_revenue_at_risk,
            "realized_noshow_loss": realized_noshow_loss,
            "confirmed_revenue_protected": confirmed_revenue_protected,
            "total_reminders": len(reminders),
            "unread_reminders": unread_reminders,
            "acknowledged_reminders": acknowledged_reminders,
        },
        "risk_distribution": risk_distribution,
        "status_breakdown": status_breakdown,
        "department_breakdown": department_breakdown,
        "neighbourhood_hotspots": neighbourhood_hotspots,
        "lead_time_analysis": lead_time_analysis,
        "patient_directory": [
            {"patient_code": code, "patient_name": name} for code, name in patient_directory
        ],
    }
