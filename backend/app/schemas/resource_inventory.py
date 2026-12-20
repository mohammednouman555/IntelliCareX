from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ResourceBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    category: str = Field(min_length=1, max_length=50)
    quantity: int = Field(ge=0)
    unit: str = Field(default="Units", min_length=1, max_length=30)
    location: str = Field(min_length=1, max_length=150)
    status: str = Field(min_length=1, max_length=30)
    notes: str | None = None


class ResourceCreate(ResourceBase):
    hospital_id: UUID | None = None


class ResourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    quantity: int | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    location: str | None = Field(default=None, min_length=1, max_length=150)
    status: str | None = Field(default=None, min_length=1, max_length=30)
    notes: str | None = None


class ResourceResponse(ResourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hospital_id: UUID
    created_at: datetime
    updated_at: datetime


class SuppliesInventoryCreate(ResourceCreate):
    pass


class SuppliesInventoryUpdate(ResourceUpdate):
    pass


class SuppliesInventoryResponse(ResourceResponse):
    pass


class PharmacyStockCreate(ResourceCreate):
    pass


class PharmacyStockUpdate(ResourceUpdate):
    pass


class PharmacyStockResponse(ResourceResponse):
    pass