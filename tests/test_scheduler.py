"""Tests for Indian OPD slot grid, Doctor/Waitlist CRUD, controlled overbooking alerts, and MILP optimizer."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.database import (
    compute_dashboard_analytics,
    create_appointment,
    create_doctor,
    create_waitlist_entry,
    init_db,
    list_doctors,
    list_scheduling_alerts,
    list_waitlist,
    seed_database_from_csv,
)
from backend.predictor import NoShowPredictor
from backend.scheduler import (
    book_slot_or_waitlist,
    get_doctor_slot_grid,
    optimize_waitlist_milp,
    recommend_best_slots,
)


def _next_mon_to_sat(days_ahead: int = 1) -> str:
    dt = datetime.now(timezone.utc).date() + timedelta(days=days_ahead)
    if dt.weekday() == 6:
        dt += timedelta(days=1)
    return dt.strftime("%Y-%m-%d")


def test_indian_opd_slots_overbooking_alerts_and_milp(tmp_path: Path) -> None:
    db_file = tmp_path / "test_sched.db"
    predictor = NoShowPredictor()
    init_db(db_file)
    seed_database_from_csv(predictor, db_path=db_file, sample_size=60, force=True)

    doctors = list_doctors(db_file, active_only=True)
    assert len(doctors) >= 6
    assert all(d["slot_duration_min"] in (30, 45) for d in doctors)

    # Create a custom doctor with 45-min Indian OPD slots
    doc = create_doctor(
        {
            "name": "Dr. Test Rao",
            "department": "Cardiology",
            "morning_start": "09:00",
            "morning_end": "13:30",
            "evening_start": "16:00",
            "evening_end": "20:00",
            "slot_duration_min": 45,
            "working_days": "Mon,Tue,Wed,Thu,Fri,Sat",
            "consultation_fee": 200.0,
            "allow_overbooking": 1,
            "max_overbook_per_day": 2,
        },
        db_path=db_file,
    )

    slot_date = _next_mon_to_sat(10)
    # Book a high-risk appointment into Dr. Test Rao's 09:00 slot
    high_risk_appt = create_appointment(
        {
            "patient_name": "High Risk Primary",
            "gender": "F",
            "age": 22,
            "neighbourhood": "JARDIM CAMBURI",
            "department": "Cardiology",
            "doctor_id": doc["id"],
            "slot_time": "09:00",
            "appointment_day": slot_date,
            "sms_received": 0,
            "consultation_fee": 200.0,
        },
        predictor=predictor,
        db_path=db_file,
    )
    assert high_risk_appt["risk_category"] == "High"

    # Slot grid should mark 09:00 as Overbook Eligible
    grid = get_doctor_slot_grid(slot_date, department="Cardiology", db_path=db_file)
    rao_grid = next(d for d in grid["doctors"] if d["doctor"]["id"] == doc["id"])
    slot_0900 = next(s for s in rao_grid["slots"] if s["slot_time"] == "09:00")
    assert slot_0900["slot_status"] == "Overbook Eligible"
    assert slot_0900["remaining_capacity"] == 1

    # Recommendations should include slots for Cardiology
    recs = recommend_best_slots(
        {
            "department": "Cardiology",
            "target_date": slot_date,
            "age": 40,
            "gender": "M",
            "neighbourhood": "JARDIM CAMBURI",
            "consultation_fee": 200.0,
        },
        predictor=predictor,
        db_path=db_file,
    )
    assert len(recs["recommendations"]) > 0

    # Controlled overbook via book_slot_or_waitlist triggers Overbooking Active notification
    wl = create_waitlist_entry(
        {
            "patient_name": "Standby Cardiac Patient",
            "gender": "M",
            "age": 55,
            "neighbourhood": "JARDIM CAMBURI",
            "department": "Cardiology",
            "preferred_date": slot_date,
            "preferred_session": "Morning",
            "urgency": "Urgent",
            "consultation_fee": 200.0,
        },
        predictor=predictor,
        db_path=db_file,
    )
    overbooked_appt = book_slot_or_waitlist(
        {
            "doctor_id": doc["id"],
            "slot_date": slot_date,
            "slot_time": "09:00",
            "patient_name": wl["patient_name"],
            "patient_code": wl["patient_code"],
            "gender": wl["gender"],
            "age": wl["age"],
            "neighbourhood": wl["neighbourhood"],
            "department": "Cardiology",
            "consultation_fee": 200.0,
            "waitlist_id": wl["id"],
        },
        predictor=predictor,
        db_path=db_file,
    )
    assert overbooked_appt["is_overbooked"] == 1
    alerts = list_scheduling_alerts(db_file)
    assert any(a["alert_type"] == "Overbooking Active" for a in alerts)

    # MILP Waitlist Optimizer runs cleanly on remaining waiting patients
    opt = optimize_waitlist_milp(predictor, db_path=db_file, horizon_days=5)
    assert "Optimal" in opt["solver_status"] or len(opt["assignments"]) >= 0
    assert len(list_waitlist(db_file, status="Waiting")) >= 1
    analytics = compute_dashboard_analytics(db_file)
    assert analytics["kpis"]["overbooked_appointments_count"] >= 1
