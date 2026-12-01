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
    model_name: str
    model_roc_auc: float


class AppointmentCreate(BaseModel):
    patient_name: str = Field(..., min_length=2, max_length=120)
    patient_code: Optional[str] = Field(default=None, max_length=40)
    gender: str = Field(default="F", max_length=20)
    age: int = Field(..., ge=0, le=115)
    neighbourhood: str = Field(..., min_length=1, max_length=100)
    department: str = Field(default="General Medicine", min_length=2, max_length=80)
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
