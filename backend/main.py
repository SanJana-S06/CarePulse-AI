"""FastAPI application for AI-Powered Hospital Revenue Optimization & Patient Engagement Platform."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.database import (
    DEFAULT_CSV_PATH,
    DEFAULT_DB_PATH,
    DEPARTMENTS,
    acknowledge_reminder,
    backfill_opd_schedule_data,
    bulk_remind_high_risk,
    compute_dashboard_analytics,
    create_appointment,
    create_doctor,
    create_reminder,
    create_waitlist_entry,
    delete_appointment,
    delete_doctor,
    delete_waitlist_entry,
    dismiss_scheduling_alert,
    get_appointment_by_id,
    init_db,
    list_appointments,
    list_doctors,
    list_reminders,
    list_scheduling_alerts,
    list_waitlist,
    seed_database_from_csv,
    update_appointment,
    update_doctor,
)
from backend.predictor import NoShowPredictor
from backend.scheduler import (
    book_slot_or_waitlist,
    get_doctor_slot_grid,
    optimize_waitlist_milp,
    recommend_best_slots,
)
from backend.schemas import (
    AppointmentCreate,
    AppointmentUpdate,
    BookRecommendedSlotRequest,
    DoctorCreate,
    DoctorUpdate,
    OptimizeApplyRequest,
    PredictionRequest,
    PredictionResponse,
    ReminderAcknowledge,
    ReminderCreate,
    RescheduleRequest,
    SlotRecommendRequest,
    WaitlistCreate,
)


def create_app(
    db_path: Optional[Path] = None,
    csv_path: Optional[Path] = None,
    seed_on_startup: bool = True,
) -> FastAPI:
    resolved_db = Path(os.environ.get("HOSPITAL_DB_PATH", str(db_path or DEFAULT_DB_PATH)))
    resolved_csv = Path(csv_path or DEFAULT_CSV_PATH)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        predictor = NoShowPredictor()
        init_db(resolved_db)
        if seed_on_startup:
            seeded = seed_database_from_csv(
                predictor=predictor,
                db_path=resolved_db,
                csv_path=resolved_csv,
                sample_size=120,
                force=False,
            )
            if seeded == 0:
                backfill_opd_schedule_data(
                    predictor=predictor,
                    db_path=resolved_db,
                    csv_path=resolved_csv,
                )
        application.state.predictor = predictor
        application.state.db_path = resolved_db
        application.state.csv_path = resolved_csv
        yield

    application = FastAPI(
        title="AI-Powered Hospital Revenue Optimization & Patient Engagement Platform",
        version="1.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _predictor(req: Request) -> NoShowPredictor:
        return req.app.state.predictor

    def _db(req: Request) -> Path:
        return req.app.state.db_path

    @application.get("/api/health")
    def health(request: Request) -> dict[str, Any]:
        pred = _predictor(request)
        return {
            "status": "ok",
            "model_name": pred.model_name,
            "model_roc_auc": pred.model_roc_auc,
            "database": str(_db(request)),
        }

    @application.get("/api/metadata")
    def get_metadata(request: Request) -> dict[str, Any]:
        pred = _predictor(request)
        return {
            **pred.metadata,
            "departments": DEPARTMENTS,
            "statuses": ["Scheduled", "Confirmed", "Completed", "No-Show", "Cancelled"],
        }

    @application.get("/api/model/evaluation")
    def get_model_evaluation(request: Request) -> dict[str, Any]:
        return _predictor(request).evaluation

    @application.post("/api/predict", response_model=PredictionResponse)
    def predict_no_show(payload: PredictionRequest, request: Request) -> dict[str, Any]:
        try:
            return _predictor(request).predict_one(payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/api/dashboard/analytics")
    def dashboard_analytics(request: Request) -> dict[str, Any]:
        return compute_dashboard_analytics(_db(request))

    @application.get("/api/appointments")
    def get_appointments(
        request: Request,
        search: Optional[str] = Query(default=None),
        risk_category: Optional[str] = Query(default=None),
        status: Optional[str] = Query(default=None),
        neighbourhood: Optional[str] = Query(default=None),
        patient_code: Optional[str] = Query(default=None),
        limit: int = Query(default=200, ge=1, le=500),
    ) -> dict[str, Any]:
        items = list_appointments(
            db_path=_db(request),
            search=search,
            risk_category=risk_category,
            status=status,
            neighbourhood=neighbourhood,
            patient_code=patient_code,
            limit=limit,
        )
        return {"items": items, "count": len(items)}

    @application.get("/api/appointments/{appointment_id}")
    def get_appointment(appointment_id: int, request: Request) -> dict[str, Any]:
        item = get_appointment_by_id(appointment_id, _db(request))
        if not item:
            raise HTTPException(status_code=404, detail="Appointment not found.")
        return item

    @application.post("/api/appointments", status_code=201)
    def add_appointment(payload: AppointmentCreate, request: Request) -> dict[str, Any]:
        try:
            return create_appointment(payload.model_dump(), _predictor(request), _db(request))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.put("/api/appointments/{appointment_id}")
    def edit_appointment(
        appointment_id: int, payload: AppointmentUpdate, request: Request
    ) -> dict[str, Any]:
        try:
            updated = update_appointment(
                appointment_id,
                payload.model_dump(exclude_unset=True),
                _predictor(request),
                _db(request),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not updated:
            raise HTTPException(status_code=404, detail="Appointment not found.")
        return updated

    @application.post("/api/appointments/{appointment_id}/reschedule")
    def reschedule_appointment(
        appointment_id: int, payload: RescheduleRequest, request: Request
    ) -> dict[str, Any]:
        updates: dict[str, Any] = {
            "appointment_day": payload.appointment_day,
            "status": "Scheduled",
        }
        if payload.slot_time is not None:
            updates["slot_time"] = payload.slot_time
        if payload.notes is not None:
            updates["notes"] = payload.notes
        try:
            updated = update_appointment(appointment_id, updates, _predictor(request), _db(request))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not updated:
            raise HTTPException(status_code=404, detail="Appointment not found.")
        return updated

    @application.delete("/api/appointments/{appointment_id}")
    def remove_appointment(appointment_id: int, request: Request) -> dict[str, Any]:
        deleted = delete_appointment(appointment_id, _db(request))
        if not deleted:
            raise HTTPException(status_code=404, detail="Appointment not found.")
        return {"deleted": True, "id": appointment_id}

    @application.get("/api/reminders")
    def get_reminders(
        request: Request,
        patient_code: Optional[str] = Query(default=None),
        status: Optional[str] = Query(default=None),
        appointment_id: Optional[int] = Query(default=None),
    ) -> dict[str, Any]:
        items = list_reminders(
            db_path=_db(request),
            patient_code=patient_code,
            status=status,
            appointment_id=appointment_id,
        )
        return {"items": items, "count": len(items)}

    @application.post("/api/reminders", status_code=201)
    def send_reminder(payload: ReminderCreate, request: Request) -> dict[str, Any]:
        created = create_reminder(
            appointment_id=payload.appointment_id,
            channel=payload.channel,
            title=payload.title,
            message=payload.message,
            predictor=_predictor(request),
            db_path=_db(request),
        )
        if not created:
            raise HTTPException(status_code=404, detail="Target appointment not found.")
        return created

    @application.post("/api/reminders/bulk-high-risk")
    def send_bulk_high_risk(request: Request) -> dict[str, Any]:
        return bulk_remind_high_risk(_predictor(request), _db(request))

    @application.patch("/api/reminders/{reminder_id}/acknowledge")
    def ack_reminder(
        reminder_id: int, payload: ReminderAcknowledge, request: Request
    ) -> dict[str, Any]:
        updated = acknowledge_reminder(
            reminder_id=reminder_id,
            status=payload.status,
            patient_response=payload.patient_response,
            predictor=_predictor(request),
            db_path=_db(request),
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Reminder not found.")
        return updated

    # -----------------------------------------------------------------------
    # Doctors, Waitlist & Smart Scheduling Optimization (Module 3)
    # -----------------------------------------------------------------------

    @application.get("/api/doctors")
    def get_doctors(request: Request, active_only: bool = False) -> dict[str, Any]:
        items = list_doctors(db_path=_db(request), active_only=active_only)
        return {"items": items, "count": len(items)}

    @application.post("/api/doctors", status_code=201)
    def add_doctor(payload: DoctorCreate, request: Request) -> dict[str, Any]:
        return create_doctor(payload.model_dump(), db_path=_db(request))

    @application.put("/api/doctors/{doctor_id}")
    def edit_doctor(doctor_id: int, payload: DoctorUpdate, request: Request) -> dict[str, Any]:
        updated = update_doctor(
            doctor_id, payload.model_dump(exclude_unset=True), db_path=_db(request)
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Doctor not found.")
        return updated

    @application.delete("/api/doctors/{doctor_id}")
    def remove_doctor(doctor_id: int, request: Request) -> dict[str, Any]:
        if not delete_doctor(doctor_id, db_path=_db(request)):
            raise HTTPException(status_code=404, detail="Doctor not found.")
        return {"deleted": True, "id": doctor_id}

    @application.get("/api/waitlist")
    def get_waitlist(request: Request, status: Optional[str] = "Waiting") -> dict[str, Any]:
        items = list_waitlist(db_path=_db(request), status=status)
        return {"items": items, "count": len(items)}

    @application.post("/api/waitlist", status_code=201)
    def add_waitlist(payload: WaitlistCreate, request: Request) -> dict[str, Any]:
        try:
            return create_waitlist_entry(payload.model_dump(), _predictor(request), _db(request))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.delete("/api/waitlist/{waitlist_id}")
    def remove_waitlist(waitlist_id: int, request: Request) -> dict[str, Any]:
        if not delete_waitlist_entry(waitlist_id, db_path=_db(request)):
            raise HTTPException(status_code=404, detail="Waitlist entry not found.")
        return {"deleted": True, "id": waitlist_id}

    @application.get("/api/scheduling/slots")
    def get_slots(
        request: Request,
        date: str = Query(..., description="YYYY-MM-DD"),
        department: Optional[str] = Query(default=None),
    ) -> dict[str, Any]:
        try:
            return get_doctor_slot_grid(date_str=date, department=department, db_path=_db(request))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/scheduling/recommend")
    def recommend_slots(payload: SlotRecommendRequest, request: Request) -> dict[str, Any]:
        try:
            return recommend_best_slots(payload.model_dump(), _predictor(request), _db(request))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/scheduling/book", status_code=201)
    def book_recommended_slot(payload: BookRecommendedSlotRequest, request: Request) -> dict[str, Any]:
        try:
            return book_slot_or_waitlist(payload.model_dump(), _predictor(request), _db(request))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/scheduling/optimize-waitlist")
    def run_waitlist_optimizer(
        request: Request, horizon_days: int = Query(default=5, ge=1, le=14)
    ) -> dict[str, Any]:
        return optimize_waitlist_milp(_predictor(request), _db(request), horizon_days=horizon_days)

    @application.post("/api/scheduling/optimize-waitlist/apply")
    def apply_waitlist_optimizer(payload: OptimizeApplyRequest, request: Request) -> dict[str, Any]:
        db = _db(request)
        pred = _predictor(request)
        waitlist_map = {w["id"]: w for w in list_waitlist(db_path=db, status="Waiting")}
        booked = []
        for item in payload.assignments:
            wl = waitlist_map.get(item.waitlist_id)
            if not wl:
                continue
            appt = book_slot_or_waitlist(
                {
                    "doctor_id": item.doctor_id,
                    "slot_date": item.slot_date,
                    "slot_time": item.slot_time,
                    "patient_name": wl["patient_name"],
                    "patient_code": wl["patient_code"],
                    "gender": wl["gender"],
                    "age": wl["age"],
                    "neighbourhood": wl["neighbourhood"],
                    "department": wl["department"],
                    "scholarship": wl["scholarship"],
                    "hypertension": wl["hypertension"],
                    "diabetes": wl["diabetes"],
                    "alcoholism": wl["alcoholism"],
                    "handicap": wl["handicap"],
                    "sms_received": wl["sms_received"],
                    "consultation_fee": wl["consultation_fee"],
                    "waitlist_id": wl["id"],
                    "notes": f"Assigned via MILP Smart Scheduler ({wl['urgency']} priority)",
                },
                predictor=pred,
                db_path=db,
            )
            booked.append(appt)
        return {"applied_count": len(booked), "appointments": booked}

    @application.get("/api/scheduling/alerts")
    def get_scheduling_alerts(
        request: Request, include_dismissed: bool = False
    ) -> dict[str, Any]:
        items = list_scheduling_alerts(db_path=_db(request), include_dismissed=include_dismissed)
        return {"items": items, "count": len(items)}

    @application.patch("/api/scheduling/alerts/{alert_id}/dismiss")
    def dismiss_alert(alert_id: int, request: Request) -> dict[str, Any]:
        if not dismiss_scheduling_alert(alert_id, db_path=_db(request)):
            raise HTTPException(status_code=404, detail="Scheduling alert not found.")
        return {"dismissed": True, "id": alert_id}

    @application.post("/api/admin/reset-seed")
    def reset_seed(request: Request) -> dict[str, Any]:
        count = seed_database_from_csv(
            predictor=_predictor(request),
            db_path=_db(request),
            csv_path=request.app.state.csv_path,
            sample_size=120,
            force=True,
        )
        return {"reseeded_appointments": count}

    return application


app = create_app()
