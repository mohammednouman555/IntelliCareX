from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StaffBase(BaseModel):
    staff_code: str = Field(min_length=2, max_length=30)
    full_name: str = Field(min_length=2, max_length=150)
    role: str = Field(min_length=2, max_length=50)
    specialization: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    department_id: UUID
    status: str = Field(default="Active", max_length=30)


class StaffCreate(StaffBase):
    pass


class StaffUpdate(BaseModel):
    staff_code: str | None = Field(default=None, min_length=2, max_length=30)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role: str | None = Field(default=None, min_length=2, max_length=50)
    specialization: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    department_id: UUID | None = None
    status: str | None = Field(default=None, max_length=30)


class StaffResponse(StaffBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: object