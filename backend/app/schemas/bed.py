from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BedBase(BaseModel):
    bed_code: str = Field(min_length=2, max_length=30)
    ward: str = Field(min_length=2, max_length=100)
    bed_type: str = Field(min_length=2, max_length=50)
    status: str = Field(default="Available", max_length=30)
    department_id: UUID


class BedCreate(BedBase):
    pass


class BedUpdate(BaseModel):
    bed_code: str | None = Field(default=None, min_length=2, max_length=30)
    ward: str | None = Field(default=None, min_length=2, max_length=100)
    bed_type: str | None = Field(default=None, min_length=2, max_length=50)
    status: str | None = Field(default=None, max_length=30)
    department_id: UUID | None = None


class BedResponse(BedBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: object