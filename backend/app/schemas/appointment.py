from datetime import datetime
from uuid import UUID

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class AppointmentBase(BaseModel):
    patient_id: UUID
    doctor_id: UUID
    department_id: UUID
    appointment_time: datetime
    duration_minutes: int = Field(
        default=30,
        ge=5,
        le=240,
        multiple_of=5,
    )
    appointment_type: str = Field(
        default="Consultation",
        max_length=50,
    )
    status: str = Field(
        default="Scheduled",
        max_length=30,
    )
    notes: str | None = None


class AppointmentCreate(AppointmentBase):
    status: Literal["Scheduled"] = "Scheduled"


class AppointmentUpdate(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def reject_null_required_fields(cls, data):
        if isinstance(data, dict):
            required_fields = {
                "patient_id",
                "doctor_id",
                "department_id",
                "appointment_time",
                "duration_minutes",
                "appointment_type",
                "status",
            }

            for field in required_fields:
                if field in data and data[field] is None:
                    raise ValueError(
                        f"{field} cannot be null."
                    )

        return data
    patient_id: UUID | None = None
    doctor_id: UUID | None = None
    department_id: UUID | None = None
    appointment_time: datetime | None = None
    duration_minutes: int | None = Field(
        default=None,
        ge=5,
        le=240,
        multiple_of=5,
    )
    appointment_type: str | None = Field(
        default=None,
        max_length=50,
    )
    status: Literal[
        "Scheduled",
        "Confirmed",
        "In Progress",
        "Completed",
        "Cancelled",
        "No Show",
    ] | None = None
    notes: str | None = None


class AppointmentResponse(AppointmentBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime