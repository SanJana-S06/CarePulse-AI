"""Pydantic schemas for request/response validation."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class PredictionRequest(BaseModel):
    gender: Optional[str] = Field(default="F", description="Patient gender (F/M/Other)")
    age: Optional[float] = Field(default=37, ge=0, le=115, description="Patient age in years")
    neighbourhood: Optional[str] = Field(default="JARDIM CAMBURI")
    scheduled_day: Optional[str] = Field(default=None, description="ISO datetime when booked")
    appointment_day: str = Field(..., description="ISO date/datetime of appointment")
    scholarship: int = Field(default=0, ge=0, le=1)
    hypertension: int = Field(default=0, ge=0, le=1)
    diabetes: int = Field(default=0, ge=0, le=1)
    alcoholism: int = Field(default=0, ge=0, le=1)
    handicap: int = Field(default=0, ge=0, le=4)
    sms_received: int = Field(default=0, ge=0, le=1)
    consultation_fee: float = Field(default=150.0, gt=0, le=50000)

    @field_validator("gender", mode="before")
    @classmethod
    def normalize_gender(cls, v: object) -> str:
        if v is None or str(v).strip() == "":
            return "UNKNOWN"
        return str(v).strip().upper()

    @field_validator("neighbourhood", mode="before")
    @classmethod
    def normalize_neighbourhood(cls, v: object) -> str:
        if v is None or str(v).strip() == "":
            return "UNKNOWN"
        return str(v).strip().upper()


class PredictionResponse(BaseModel):
    no_show_probability: float
    risk_category: Literal["Low", "Medium", "High"]
    revenue_at_risk: float
    consultation_fee: float
    recommended_action: str
    feature_signals: dict[str, object]
    shap_factors: list[dict[str, object]] = Field(default_factory=list)
    model_name: str
    model_roc_auc: float
    model_pr_auc: float = 0.0


class AppointmentCreate(BaseModel):
    patient_name: str = Field(..., min_length=2, max_length=120)
    patient_code: Optional[str] = Field(default=None, max_length=40)
    gender: str = Field(default="F", max_length=20)
    age: int = Field(..., ge=0, le=115)
    neighbourhood: str = Field(..., min_length=1, max_length=100)
    department: str = Field(default="General Medicine", min_length=2, max_length=80)
    doctor_id: Optional[int] = Field(default=None)
    slot_time: Optional[str] = Field(default="09:00", max_length=10)
    is_overbooked: int = Field(default=0, ge=0, le=1)
    scheduled_day: Optional[str] = Field(default=None)
    appointment_day: str = Field(..., min_length=4)
    scholarship: int = Field(default=0, ge=0, le=1)
    hypertension: int = Field(default=0, ge=0, le=1)
    diabetes: int = Field(default=0, ge=0, le=1)
    alcoholism: int = Field(default=0, ge=0, le=1)
    handicap: int = Field(default=0, ge=0, le=4)
    sms_received: int = Field(default=0, ge=0, le=1)
    consultation_fee: float = Field(default=150.0, gt=0, le=50000)
    status: Literal["Scheduled", "Confirmed", "Completed", "No-Show", "Cancelled"] = "Scheduled"
    notes: str = Field(default="", max_length=500)
    auto_remind: bool = Field(default=True)


class AppointmentUpdate(BaseModel):
    patient_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    gender: Optional[str] = Field(default=None, max_length=20)
    age: Optional[int] = Field(default=None, ge=0, le=115)
    neighbourhood: Optional[str] = Field(default=None, min_length=1, max_length=100)
    department: Optional[str] = Field(default=None, min_length=2, max_length=80)
    doctor_id: Optional[int] = None
    slot_time: Optional[str] = Field(default=None, max_length=10)
    is_overbooked: Optional[int] = Field(default=None, ge=0, le=1)
    scheduled_day: Optional[str] = None
    appointment_day: Optional[str] = None
    scholarship: Optional[int] = Field(default=None, ge=0, le=1)
    hypertension: Optional[int] = Field(default=None, ge=0, le=1)
    diabetes: Optional[int] = Field(default=None, ge=0, le=1)
    alcoholism: Optional[int] = Field(default=None, ge=0, le=1)
    handicap: Optional[int] = Field(default=None, ge=0, le=4)
    sms_received: Optional[int] = Field(default=None, ge=0, le=1)
    consultation_fee: Optional[float] = Field(default=None, gt=0, le=50000)
    status: Optional[Literal["Scheduled", "Confirmed", "Completed", "No-Show", "Cancelled"]] = None
    notes: Optional[str] = Field(default=None, max_length=500)


class RescheduleRequest(BaseModel):
    appointment_day: str = Field(..., min_length=4)
    slot_time: Optional[str] = Field(default=None, max_length=10)
    notes: Optional[str] = Field(default=None, max_length=500)


class ReminderCreate(BaseModel):
    appointment_id: int
    channel: Literal["In-App", "SMS", "Email"] = "In-App"
    title: Optional[str] = Field(default=None, max_length=160)
    message: Optional[str] = Field(default=None, max_length=600)


class ReminderAcknowledge(BaseModel):
    status: Literal["Read", "Acknowledged"] = "Acknowledged"
    patient_response: Optional[Literal["Confirmed Attendance", "Requested Reschedule", "Acknowledged"]] = (
        "Confirmed Attendance"
    )


class DoctorCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    department: str = Field(..., min_length=2, max_length=80)
    morning_start: str = Field(default="09:00", pattern=r"^\d{2}:\d{2}$")
    morning_end: str = Field(default="13:30", pattern=r"^\d{2}:\d{2}$")
    evening_start: str = Field(default="16:00", pattern=r"^\d{2}:\d{2}$")
    evening_end: str = Field(default="20:00", pattern=r"^\d{2}:\d{2}$")
    slot_duration_min: Literal[30, 45] = 30
    working_days: str = Field(default="Mon,Tue,Wed,Thu,Fri,Sat", min_length=3, max_length=60)
    consultation_fee: float = Field(default=150.0, gt=0, le=50000)
    allow_overbooking: int = Field(default=1, ge=0, le=1)
    max_overbook_per_day: int = Field(default=2, ge=0, le=6)
    is_active: int = Field(default=1, ge=0, le=1)


class DoctorUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    department: Optional[str] = Field(default=None, min_length=2, max_length=80)
    morning_start: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    morning_end: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    evening_start: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    evening_end: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    slot_duration_min: Optional[Literal[30, 45]] = None
    working_days: Optional[str] = Field(default=None, min_length=3, max_length=60)
    consultation_fee: Optional[float] = Field(default=None, gt=0, le=50000)
    allow_overbooking: Optional[int] = Field(default=None, ge=0, le=1)
    max_overbook_per_day: Optional[int] = Field(default=None, ge=0, le=6)
    is_active: Optional[int] = Field(default=None, ge=0, le=1)


class WaitlistCreate(BaseModel):
    patient_name: str = Field(..., min_length=2, max_length=120)
    patient_code: Optional[str] = Field(default=None, max_length=40)
    gender: str = Field(default="F", max_length=20)
    age: int = Field(..., ge=0, le=115)
    neighbourhood: str = Field(default="JARDIM CAMBURI", min_length=1, max_length=100)
    department: str = Field(default="General Medicine", min_length=2, max_length=80)
    preferred_date: str = Field(..., min_length=4)
    preferred_session: Literal["Morning", "Evening", "Any"] = "Any"
    urgency: Literal["Normal", "Priority", "Urgent"] = "Normal"
    scholarship: int = Field(default=0, ge=0, le=1)
    hypertension: int = Field(default=0, ge=0, le=1)
    diabetes: int = Field(default=0, ge=0, le=1)
    alcoholism: int = Field(default=0, ge=0, le=1)
    handicap: int = Field(default=0, ge=0, le=4)
    sms_received: int = Field(default=1, ge=0, le=1)
    consultation_fee: float = Field(default=150.0, gt=0, le=50000)
    notes: str = Field(default="", max_length=400)


class SlotRecommendRequest(BaseModel):
    department: str = Field(default="General Medicine")
    target_date: str = Field(..., min_length=4)
    gender: str = Field(default="F")
    age: int = Field(default=35, ge=0, le=115)
    neighbourhood: str = Field(default="JARDIM CAMBURI")
    scheduled_day: Optional[str] = None
    scholarship: int = Field(default=0, ge=0, le=1)
    hypertension: int = Field(default=0, ge=0, le=1)
    diabetes: int = Field(default=0, ge=0, le=1)
    alcoholism: int = Field(default=0, ge=0, le=1)
    handicap: int = Field(default=0, ge=0, le=4)
    sms_received: int = Field(default=1, ge=0, le=1)
    consultation_fee: float = Field(default=150.0, gt=0, le=50000)


class BookRecommendedSlotRequest(BaseModel):
    doctor_id: int
    slot_date: str = Field(..., min_length=4)
    slot_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    patient_name: str = Field(..., min_length=2, max_length=120)
    patient_code: Optional[str] = None
    gender: str = Field(default="F")
    age: int = Field(..., ge=0, le=115)
    neighbourhood: str = Field(default="JARDIM CAMBURI")
    department: str = Field(default="General Medicine")
    scholarship: int = Field(default=0, ge=0, le=1)
    hypertension: int = Field(default=0, ge=0, le=1)
    diabetes: int = Field(default=0, ge=0, le=1)
    alcoholism: int = Field(default=0, ge=0, le=1)
    handicap: int = Field(default=0, ge=0, le=4)
    sms_received: int = Field(default=1, ge=0, le=1)
    consultation_fee: float = Field(default=150.0, gt=0, le=50000)
    waitlist_id: Optional[int] = None
    notes: str = Field(default="", max_length=500)


class OptimizeApplyItem(BaseModel):
    waitlist_id: int
    doctor_id: int
    slot_date: str
    slot_time: str


class OptimizeApplyRequest(BaseModel):
    assignments: list[OptimizeApplyItem]
