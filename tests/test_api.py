"""End-to-end API tests covering CRUD, live ML scoring, reminders, and dynamic analytics."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import create_app


def test_crud_reminders_and_dynamic_analytics(tmp_path: Path) -> None:
    db_file = tmp_path / "test_hospital.db"
    app = create_app(db_path=db_file, seed_on_startup=True)

    with TestClient(app) as client:
        # 1. Health & initial analytics from seeded CSV records
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["model_roc_auc"] > 0.7

        initial_analytics = client.get("/api/dashboard/analytics").json()
        initial_total = initial_analytics["kpis"]["total_appointments"]
        assert initial_total == 120

        # 2. Create appointment -> scored by ML model & persisted in SQLite
        create_res = client.post(
            "/api/appointments",
            json={
                "patient_name": "Test Patient Alpha",
                "gender": "F",
                "age": 25,
                "neighbourhood": "UNSEEN_TEST_AREA",
                "department": "Cardiology",
                "scheduled_day": "2026-12-01T10:00:00Z",
                "appointment_day": "2026-12-20",
                "consultation_fee": 200.0,
                "hypertension": 1,
                "sms_received": 0,
                "auto_remind": True,
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()
        appt_id = created["id"]
        assert 0.0 <= created["no_show_probability"] <= 1.0
        assert created["risk_category"] in {"Low", "Medium", "High"}

        # Analytics dynamically reflects new appointment count
        after_create_analytics = client.get("/api/dashboard/analytics").json()
        assert after_create_analytics["kpis"]["total_appointments"] == initial_total + 1

        # 3. Update appointment -> reschedules to same-day & updates risk
        update_res = client.put(
            f"/api/appointments/{appt_id}",
            json={
                "appointment_day": "2026-12-01",
                "sms_received": 1,
            },
        )
        assert update_res.status_code == 200
        updated = update_res.json()
        assert updated["appointment_day"] == "2026-12-01"
        assert updated["sms_received"] == 1

        # 4. Send reminder and acknowledge via Patient Portal workflow
        rem_res = client.post(
            "/api/reminders",
            json={"appointment_id": appt_id, "channel": "In-App"},
        )
        assert rem_res.status_code == 201
        rem_id = rem_res.json()["id"]

        ack_res = client.patch(
            f"/api/reminders/{rem_id}/acknowledge",
            json={"status": "Acknowledged", "patient_response": "Confirmed Attendance"},
        )
        assert ack_res.status_code == 200
        assert ack_res.json()["status"] == "Acknowledged"

        # Confirming reminder transitioned appointment to Confirmed
        fetched = client.get(f"/api/appointments/{appt_id}").json()
        assert fetched["status"] == "Confirmed"

        # 5. Delete appointment -> cascades & updates analytics
        del_res = client.delete(f"/api/appointments/{appt_id}")
        assert del_res.status_code == 200
        assert client.get(f"/api/appointments/{appt_id}").status_code == 404

        after_del_analytics = client.get("/api/dashboard/analytics").json()
        assert after_del_analytics["kpis"]["total_appointments"] == initial_total
