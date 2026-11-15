from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PatientBase(BaseModel):
    patient_code: str = Field(min_length=2, max_length=30)
    full_name: str = Field(min_length=2, max_length=150)
    date_of_birth: date
    gender: str = Field(min_length=1, max_length=30)
    phone: str | None = Field(default=None, max_length=20)
    department: str = Field(min_length=2, max_length=100)
    status: str = Field(default="Registered", max_length=30)

    @field_validator("patient_code", "full_name", "gender", "department", "status")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty.")
        return value

    @field_validator("date_of_birth")
    @classmethod
    def validate_birth_date(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        return value

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class PatientCreate(PatientBase):
    hospital_id: UUID | None = None


class PatientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_code: str | None = Field(default=None, min_length=2, max_length=30)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, min_length=1, max_length=30)
    phone: str | None = Field(default=None, max_length=20)
    department: str | None = Field(default=None, min_length=2, max_length=100)
    status: str | None = Field(default=None, max_length=30)

    @field_validator("patient_code", "full_name", "gender", "department", "status")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty.")
        return value

    @field_validator("date_of_birth")
    @classmethod
    def validate_optional_birth_date(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        return value

    @field_validator("phone")
    @classmethod
    def normalize_optional_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class PatientResponse(PatientBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hospital_id: UUID | None
    created_at: datetime