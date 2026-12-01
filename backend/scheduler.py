"""Smart OPD appointment scheduling, Indian clinic slot generation, and MILP optimization."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from backend.database import (
    DEFAULT_DB_PATH,
    _generate_slot_times_for_doctor,
    create_appointment,
    get_connection,
    get_doctor_by_id,
    list_doctors,
    list_waitlist,
    mark_waitlist_scheduled,
)
from backend.predictor import NoShowPredictor

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
URGENCY_WEIGHTS = {"Urgent": 1.5, "Priority": 1.25, "Normal": 1.0}


def _session_for_time(slot_time: str, doctor: dict[str, Any]) -> str:
    m_end = str(doctor.get("morning_end", "13:30"))
    return "Morning OPD" if slot_time < m_end else "Evening OPD"


def _is_working_day(date_str: str, working_days_csv: str) -> bool:
    dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
    day_abbr = WEEKDAY_NAMES[dt.weekday()]
    allowed = {d.strip() for d in working_days_csv.split(",") if d.strip()}
    return day_abbr in allowed


def get_doctor_slot_grid(
    date_str: str,
    department: Optional[str] = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Build live Indian OPD slot availability grid with controlled overbooking status."""
    doctors = list_doctors(db_path=db_path, active_only=True)
    if department and department != "All":
        doctors = [d for d in doctors if d["department"] == department]

    with get_connection(db_path) as conn:
        appts = [
            dict(r)
            for r in conn.execute(
                """
                SELECT * FROM appointments
                WHERE appointment_day = ? AND status IN ('Scheduled', 'Confirmed')
                """,
                (date_str[:10],),
            ).fetchall()
        ]

    # Index active appointments by (doctor_id, slot_time)
    slot_bookings: dict[tuple[int, str], list[dict[str, Any]]] = {}
    overbooked_per_doc: dict[int, int] = {}
    for a in appts:
        doc_id = a.get("doctor_id")
        if doc_id is None:
            continue
        doc_id = int(doc_id)
        st = str(a.get("slot_time") or "09:00")
        slot_bookings.setdefault((doc_id, st), []).append(a)
        if int(a.get("is_overbooked") or 0) == 1:
            overbooked_per_doc[doc_id] = overbooked_per_doc.get(doc_id, 0) + 1

    doctor_grids: list[dict[str, Any]] = []
    summary = {"open_slots": 0, "overbook_eligible_slots": 0, "full_slots": 0, "overbooked_slots": 0}

    for doc in doctors:
        doc_id = int(doc["id"])
        working_today = _is_working_day(date_str, doc["working_days"])
        used_overbooks = overbooked_per_doc.get(doc_id, 0)
        max_overbooks = int(doc.get("max_overbook_per_day", 2))
        can_overbook_more = bool(doc.get("allow_overbooking", 1)) and (used_overbooks < max_overbooks)

        slots_out: list[dict[str, Any]] = []
        if working_today:
            for st in _generate_slot_times_for_doctor(doc):
                booked = slot_bookings.get((doc_id, st), [])
                session = _session_for_time(st, doc)
                if len(booked) == 0:
                    slot_status = "Open"
                    remaining_cap = 1
                    note = "Available standard OPD slot"
                    summary["open_slots"] += 1
                elif len(booked) == 1:
                    existing = booked[0]
                    if existing["risk_category"] == "High" and can_overbook_more:
                        slot_status = "Overbook Eligible"
                        remaining_cap = 1
                        note = (
                            f"High no-show risk ({round(existing['no_show_probability'] * 100, 1)}%) "
                            f"for {existing['patient_code']} — 1 controlled standby allowed"
                        )
                        summary["overbook_eligible_slots"] += 1
                    else:
                        slot_status = "Full"
                        remaining_cap = 0
                        note = (
                            f"Booked by {existing['patient_code']} "
                            f"({existing['risk_category']} risk)"
                        )
                        summary["full_slots"] += 1
                else:
                    slot_status = "Overbooked"
                    remaining_cap = 0
                    note = f"Controlled overbook active ({len(booked)} patients)"
                    summary["overbooked_slots"] += 1

                slots_out.append(
                    {
                        "slot_time": st,
                        "session": session,
                        "slot_status": slot_status,
                        "remaining_capacity": remaining_cap,
                        "booked_count": len(booked),
                        "booked_patients": [
                            {
                                "id": b["id"],
                                "patient_code": b["patient_code"],
                                "patient_name": b["patient_name"],
                                "risk_category": b["risk_category"],
                                "no_show_probability": b["no_show_probability"],
                                "is_overbooked": int(b.get("is_overbooked") or 0),
                                "status": b["status"],
                            }
                            for b in booked
                        ],
                        "note": note,
                    }
                )

        doctor_grids.append(
            {
                "doctor": doc,
                "working_today": working_today,
                "overbooked_today": used_overbooks,
                "max_overbook_per_day": max_overbooks,
                "slots": slots_out,
            }
        )

    return {
        "date": date_str[:10],
        "summary": summary,
        "doctors": doctor_grids,
    }


def recommend_best_slots(
    req: dict[str, Any],
    predictor: NoShowPredictor,
    db_path: Path = DEFAULT_DB_PATH,
    top_k: int = 8,
) -> dict[str, Any]:
    """Recommend optimal doctor + Indian OPD time slots for a booking request."""
    target_date = req["target_date"][:10]
    department = req.get("department", "General Medicine")
    fee = float(req.get("consultation_fee", 150.0))

    # Inspect target_date and next 2 days so Sunday or full-day queries still surface best options
    base_dt = datetime.strptime(target_date, "%Y-%m-%d")
    candidate_dates = [(base_dt + timedelta(days=offset)).strftime("%Y-%m-%d") for offset in range(3)]

    ranked: list[dict[str, Any]] = []
    for day_offset, day_str in enumerate(candidate_dates):
        pred = predictor.predict_one(
            {
                "gender": req.get("gender", "F"),
                "age": req.get("age", 35),
                "neighbourhood": req.get("neighbourhood", "JARDIM CAMBURI"),
                "scheduled_day": req.get("scheduled_day"),
                "appointment_day": day_str,
                "scholarship": req.get("scholarship", 0),
                "hypertension": req.get("hypertension", 0),
                "diabetes": req.get("diabetes", 0),
                "alcoholism": req.get("alcoholism", 0),
                "handicap": req.get("handicap", 0),
                "sms_received": req.get("sms_received", 1),
                "consultation_fee": fee,
            }
        )
        new_prob = pred["no_show_probability"]
        show_prob_new = 1.0 - new_prob

        grid = get_doctor_slot_grid(day_str, department=department, db_path=db_path)
        for doc_entry in grid["doctors"]:
            doc = doc_entry["doctor"]
            if not doc_entry["working_today"]:
                continue
            for slot in doc_entry["slots"]:
                if slot["remaining_capacity"] <= 0:
                    continue

                is_overbook = slot["slot_status"] == "Overbook Eligible"
                expected_rev = fee * show_prob_new
                collision_risk = 0.0
                if is_overbook and slot["booked_patients"]:
                    existing = slot["booked_patients"][0]
                    show_prob_existing = 1.0 - float(existing["no_show_probability"])
                    collision_risk = show_prob_existing * show_prob_new
                    # Penalize collision slightly and prefer exact target date
                    score = expected_rev - (collision_risk * fee * 0.55) - (day_offset * 6.0)
                    reason = (
                        f"Controlled overbook alongside high-risk {existing['patient_code']} "
                        f"({round(existing['no_show_probability'] * 100, 1)}% no-show); "
                        f"collision risk {round(collision_risk * 100, 1)}%"
                    )
                else:
                    # Slight preference for morning OPD & target date
                    morning_bonus = 4.0 if slot["session"] == "Morning OPD" else 0.0
                    score = expected_rev + morning_bonus - (day_offset * 6.0)
                    reason = f"Open {doc['slot_duration_min']}-min {slot['session']} slot with {doc['name']}"

                ranked.append(
                    {
                        "doctor_id": int(doc["id"]),
                        "doctor_name": doc["name"],
                        "department": doc["department"],
                        "slot_date": day_str,
                        "slot_time": slot["slot_time"],
                        "session": slot["session"],
                        "slot_duration_min": int(doc["slot_duration_min"]),
                        "slot_status": slot["slot_status"],
                        "is_overbook": is_overbook,
                        "patient_no_show_probability": new_prob,
                        "expected_revenue_recovered": round(expected_rev, 2),
                        "collision_risk_pct": round(collision_risk * 100, 1),
                        "optimization_score": round(score, 2),
                        "recommendation_reason": reason,
                    }
                )

    ranked.sort(key=lambda x: x["optimization_score"], reverse=True)
    return {
        "department": department,
        "requested_date": target_date,
        "recommendations": ranked[:top_k],
    }


def optimize_waitlist_milp(
    predictor: NoShowPredictor,
    db_path: Path = DEFAULT_DB_PATH,
    horizon_days: int = 5,
) -> dict[str, Any]:
    """
    Solve a Mixed-Integer Linear Program (scipy.optimize.milp) matching waiting patients
    to open and controlled-overbook Indian OPD slots to maximize expected recovered revenue.
    """
    waiting = list_waitlist(db_path=db_path, status="Waiting")
    if not waiting:
        return {
            "solver_status": "No waiting patients in queue",
            "assignments": [],
            "total_expected_revenue_recovered": 0.0,
            "overbooked_assignments": 0,
            "open_assignments": 0,
        }

    today = datetime.now(timezone.utc).date()
    horizon_dates = [(today + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(horizon_days)]

    # Gather all candidate slots across horizon_dates
    candidate_slots: list[dict[str, Any]] = []
    doctor_day_overbook_rem: dict[tuple[int, str], int] = {}

    for day_str in horizon_dates:
        grid = get_doctor_slot_grid(day_str, department=None, db_path=db_path)
        for doc_entry in grid["doctors"]:
            doc = doc_entry["doctor"]
            if not doc_entry["working_today"]:
                continue
            doc_id = int(doc["id"])
            rem_ob = max(0, int(doc_entry["max_overbook_per_day"]) - int(doc_entry["overbooked_today"]))
            doctor_day_overbook_rem[(doc_id, day_str)] = rem_ob
            for slot in doc_entry["slots"]:
                if slot["remaining_capacity"] <= 0:
                    continue
                is_ob = slot["slot_status"] == "Overbook Eligible"
                if is_ob and rem_ob <= 0:
                    continue
                candidate_slots.append(
                    {
                        "doctor_id": doc_id,
                        "doctor_name": doc["name"],
                        "department": doc["department"],
                        "slot_date": day_str,
                        "slot_time": slot["slot_time"],
                        "session": slot["session"],
                        "slot_duration_min": int(doc["slot_duration_min"]),
                        "slot_status": slot["slot_status"],
                        "is_overbook": is_ob,
                        "existing_patient": slot["booked_patients"][0] if slot["booked_patients"] else None,
                    }
                )

    if not candidate_slots:
        return {
            "solver_status": "No available or overbook-eligible slots in horizon",
            "assignments": [],
            "total_expected_revenue_recovered": 0.0,
            "overbooked_assignments": 0,
            "open_assignments": 0,
        }

    # Build feasible (patient_idx, slot_idx) decision variables
    pairs: list[tuple[int, int, float, float, float]] = []
    batch_inputs: list[dict[str, Any]] = []
    pair_meta: list[tuple[int, int]] = []
    now_sched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for p_idx, patient in enumerate(waiting):
        pref_sess = patient.get("preferred_session", "Any")
        for s_idx, slot in enumerate(candidate_slots):
            if patient["department"] != slot["department"]:
                continue
            if pref_sess == "Morning" and slot["session"] != "Morning OPD":
                continue
            if pref_sess == "Evening" and slot["session"] != "Evening OPD":
                continue
            batch_inputs.append(
                {
                    "gender": patient["gender"],
                    "age": patient["age"],
                    "neighbourhood": patient["neighbourhood"],
                    "scheduled_day": now_sched,
                    "appointment_day": slot["slot_date"],
                    "scholarship": patient["scholarship"],
                    "hypertension": patient["hypertension"],
                    "diabetes": patient["diabetes"],
                    "alcoholism": patient["alcoholism"],
                    "handicap": patient["handicap"],
                    "sms_received": patient["sms_received"],
                    "consultation_fee": patient["consultation_fee"],
                }
            )
            pair_meta.append((p_idx, s_idx))

    if not pairs and not batch_inputs:
        return {
            "solver_status": "No department/session-compatible slots found for current waitlist",
            "assignments": [],
            "total_expected_revenue_recovered": 0.0,
            "overbooked_assignments": 0,
            "open_assignments": 0,
        }

    preds = predictor.predict_batch(batch_inputs)
    for (p_idx, s_idx), pred in zip(pair_meta, preds):
        patient = waiting[p_idx]
        slot = candidate_slots[s_idx]
        prob_new = float(pred["no_show_probability"])
        show_new = 1.0 - prob_new
        fee = float(patient["consultation_fee"])
        urg_weight = URGENCY_WEIGHTS.get(patient.get("urgency", "Normal"), 1.0)
        expected_rev = fee * show_new

        collision_risk = 0.0
        if slot["is_overbook"] and slot["existing_patient"] is not None:
            show_existing = 1.0 - float(slot["existing_patient"]["no_show_probability"])
            collision_risk = show_existing * show_new

        net_objective = (expected_rev * urg_weight) - (collision_risk * fee * 0.65)
        if net_objective > 0:
            pairs.append((p_idx, s_idx, net_objective, expected_rev, prob_new))

    if not pairs:
        return {
            "solver_status": "No net-positive optimization assignments available",
            "assignments": [],
            "total_expected_revenue_recovered": 0.0,
            "overbooked_assignments": 0,
            "open_assignments": 0,
        }

    num_vars = len(pairs)
    # milp minimizes c @ x, so negate objective to maximize expected revenue & priority
    c = np.array([-item[2] for item in pairs], dtype=float)

    rows_a: list[np.ndarray] = []
    ub_a: list[float] = []

    # Constraint 1: Each waitlist patient assigned to at most 1 slot
    for p_idx in range(len(waiting)):
        row = np.zeros(num_vars, dtype=float)
        has_var = False
        for v_idx, (vp, _, _, _, _) in enumerate(pairs):
            if vp == p_idx:
                row[v_idx] = 1.0
                has_var = True
        if has_var:
            rows_a.append(row)
            ub_a.append(1.0)

    # Constraint 2: Each slot receives at most 1 assignment
    for s_idx in range(len(candidate_slots)):
        row = np.zeros(num_vars, dtype=float)
        has_var = False
        for v_idx, (_, vs, _, _, _) in enumerate(pairs):
            if vs == s_idx:
                row[v_idx] = 1.0
                has_var = True
        if has_var:
            rows_a.append(row)
            ub_a.append(1.0)

    # Constraint 3: Per (doctor, date) daily controlled-overbooking cap
    for (doc_id, day_str), rem_ob in doctor_day_overbook_rem.items():
        row = np.zeros(num_vars, dtype=float)
        has_var = False
        for v_idx, (_, vs, _, _, _) in enumerate(pairs):
            slot = candidate_slots[vs]
            if slot["is_overbook"] and slot["doctor_id"] == doc_id and slot["slot_date"] == day_str:
                row[v_idx] = 1.0
                has_var = True
        if has_var:
            rows_a.append(row)
            ub_a.append(float(rem_ob))

    A = np.vstack(rows_a)
    constraints = LinearConstraint(A, lb=-np.inf, ub=np.array(ub_a, dtype=float))
    res = milp(
        c=c,
        integrality=np.ones(num_vars, dtype=int),
        bounds=Bounds(0, 1),
        constraints=constraints,
    )

    assignments: list[dict[str, Any]] = []
    total_rev = 0.0
    ob_count = 0
    open_count = 0

    if res.success and res.x is not None:
        for v_idx, val in enumerate(res.x):
            if val > 0.5:
                p_idx, s_idx, obj_score, expected_rev, prob_new = pairs[v_idx]
                patient = waiting[p_idx]
                slot = candidate_slots[s_idx]
                if slot["is_overbook"]:
                    ob_count += 1
                else:
                    open_count += 1
                total_rev += expected_rev

                existing = slot["existing_patient"]
                collision_pct = (
                    round((1.0 - float(existing["no_show_probability"])) * (1.0 - prob_new) * 100, 1)
                    if existing
                    else 0.0
                )

                assignments.append(
                    {
                        "waitlist_id": int(patient["id"]),
                        "patient_name": patient["patient_name"],
                        "patient_code": patient["patient_code"],
                        "urgency": patient["urgency"],
                        "department": patient["department"],
                        "doctor_id": slot["doctor_id"],
                        "doctor_name": slot["doctor_name"],
                        "slot_date": slot["slot_date"],
                        "slot_time": slot["slot_time"],
                        "session": slot["session"],
                        "slot_status": slot["slot_status"],
                        "is_overbook": slot["is_overbook"],
                        "existing_high_risk_patient": existing["patient_code"] if existing else None,
                        "patient_no_show_probability": round(prob_new, 4),
                        "expected_revenue_recovered": round(expected_rev, 2),
                        "collision_risk_pct": collision_pct,
                        "optimization_score": round(obj_score, 2),
                    }
                )

    assignments.sort(key=lambda a: (a["slot_date"], a["slot_time"]))
    return {
        "solver_status": "Optimal MILP solution found" if res.success else f"Solver note: {res.message}",
        "assignments": assignments,
        "total_expected_revenue_recovered": round(total_rev, 2),
        "overbooked_assignments": ob_count,
        "open_assignments": open_count,
    }


def book_slot_or_waitlist(
    payload: dict[str, Any],
    predictor: NoShowPredictor,
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Book a patient into a specific doctor/time slot and optionally resolve a waitlist entry."""
    doc = get_doctor_by_id(int(payload["doctor_id"]), db_path)
    if not doc:
        raise ValueError("Selected doctor not found.")

    appt = create_appointment(
        {
            "patient_name": payload["patient_name"],
            "patient_code": payload.get("patient_code"),
            "gender": payload.get("gender", "F"),
            "age": payload["age"],
            "neighbourhood": payload.get("neighbourhood", "JARDIM CAMBURI"),
            "department": payload.get("department") or doc["department"],
            "doctor_id": int(doc["id"]),
            "slot_time": payload["slot_time"],
            "appointment_day": payload["slot_date"][:10],
            "scholarship": payload.get("scholarship", 0),
            "hypertension": payload.get("hypertension", 0),
            "diabetes": payload.get("diabetes", 0),
            "alcoholism": payload.get("alcoholism", 0),
            "handicap": payload.get("handicap", 0),
            "sms_received": payload.get("sms_received", 1),
            "consultation_fee": payload.get("consultation_fee", doc["consultation_fee"]),
            "notes": payload.get("notes") or f"Scheduled via Smart OPD Optimizer ({doc['name']})",
            "auto_remind": True,
        },
        predictor=predictor,
        db_path=db_path,
    )

    if payload.get("waitlist_id") is not None:
        mark_waitlist_scheduled(int(payload["waitlist_id"]), db_path=db_path)

    return appt
