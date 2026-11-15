from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AppointmentBase(BaseModel):
    patient_id: UUID
    doctor_id: UUID
    department_id: UUID
    appointment_time: datetime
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
    pass


class AppointmentUpdate(BaseModel):
    patient_id: UUID | None = None
    doctor_id: UUID | None = None
    department_id: UUID | None = None
    appointment_time: datetime | None = None
    appointment_type: str | None = Field(
        default=None,
        max_length=50,
    )
    status: str | None = Field(
        default=None,
        max_length=30,
    )
    notes: str | None = None


class AppointmentResponse(AppointmentBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: object