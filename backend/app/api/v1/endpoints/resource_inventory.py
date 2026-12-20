from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.resource_inventory import (
    PharmacyStockCreate,
    PharmacyStockResponse,
    PharmacyStockUpdate,
    SuppliesInventoryCreate,
    SuppliesInventoryResponse,
    SuppliesInventoryUpdate,
)
from app.services.resource_inventory_service import (
    create_resource,
    delete_resource,
    get_resource,
    list_resources,
    update_resource,
)


READ_ROLES = (
    "Admin",
    "HospitalAdmin",
    "Doctor",
    "Nurse",
    "Receptionist",
)

WRITE_ROLES = (
    "Admin",
    "HospitalAdmin",
    "Nurse",
)

DELETE_ROLES = (
    "Admin",
    "HospitalAdmin",
)


supplies_router = APIRouter(
    prefix="/supplies-inventory",
    tags=["Supplies & Inventory"],
)

pharmacy_router = APIRouter(
    prefix="/pharmacy-stock",
    tags=["Pharmacy Stock"],
)


# ============================================================
# SUPPLIES & INVENTORY
# ============================================================

@supplies_router.get(
    "/",
    response_model=list[SuppliesInventoryResponse],
)
def get_supplies_records(
    search: str = Query(default=""),
    category: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*READ_ROLES)),
):
    return list_resources(
        db,
        "supplies",
        search,
        category,
        status_filter,
        current_user,
    )


@supplies_router.get(
    "/{resource_id}",
    response_model=SuppliesInventoryResponse,
)
def get_supplies_record(
    resource_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*READ_ROLES)),
):
    return get_resource(
        db,
        "supplies",
        resource_id,
        current_user,
    )


@supplies_router.post(
    "/",
    response_model=SuppliesInventoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_supplies_record(
    data: SuppliesInventoryCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*WRITE_ROLES)),
):
    return create_resource(
        db,
        "supplies",
        data,
        current_user,
    )


@supplies_router.patch(
    "/{resource_id}",
    response_model=SuppliesInventoryResponse,
)
def update_supplies_record(
    resource_id: UUID,
    data: SuppliesInventoryUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*WRITE_ROLES)),
):
    return update_resource(
        db,
        "supplies",
        resource_id,
        data,
        current_user,
    )


@supplies_router.delete(
    "/{resource_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_supplies_record(
    resource_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*DELETE_ROLES)),
):
    delete_resource(
        db,
        "supplies",
        resource_id,
        current_user,
    )


# ============================================================
# PHARMACY STOCK
# ============================================================

@pharmacy_router.get(
    "/",
    response_model=list[PharmacyStockResponse],
)
def get_pharmacy_records(
    search: str = Query(default=""),
    category: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*READ_ROLES)),
):
    return list_resources(
        db,
        "pharmacy",
        search,
        category,
        status_filter,
        current_user,
    )


@pharmacy_router.get(
    "/{resource_id}",
    response_model=PharmacyStockResponse,
)
def get_pharmacy_record(
    resource_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*READ_ROLES)),
):
    return get_resource(
        db,
        "pharmacy",
        resource_id,
        current_user,
    )


@pharmacy_router.post(
    "/",
    response_model=PharmacyStockResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_pharmacy_record(
    data: PharmacyStockCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*WRITE_ROLES)),
):
    return create_resource(
        db,
        "pharmacy",
        data,
        current_user,
    )


@pharmacy_router.patch(
    "/{resource_id}",
    response_model=PharmacyStockResponse,
)
def update_pharmacy_record(
    resource_id: UUID,
    data: PharmacyStockUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*WRITE_ROLES)),
):
    return update_resource(
        db,
        "pharmacy",
        resource_id,
        data,
        current_user,
    )


@pharmacy_router.delete(
    "/{resource_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_pharmacy_record(
    resource_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*DELETE_ROLES)),
):
    delete_resource(
        db,
        "pharmacy",
        resource_id,
        current_user,
    )