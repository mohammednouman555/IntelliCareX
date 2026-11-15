from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AdmissionBase(BaseModel):
    patient_id: UUID
    bed_id: UUID
    admission_time: datetime
    discharge_time: datetime | None = None
    status: str = Field(
        default="Admitted",
        max_length=30,
    )
    reason: str | None = None


class AdmissionCreate(AdmissionBase):
    pass


class AdmissionUpdate(BaseModel):
    bed_id: UUID | None = None
    discharge_time: datetime | None = None
    status: str | None = Field(
        default=None,
        max_length=30,
    )
    reason: str | None = None


class AdmissionResponse(AdmissionBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: object