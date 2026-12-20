from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.staff import (
    StaffCreate,
    StaffResponse,
    StaffUpdate,
)
from app.services.staff_service import (
    create_staff,
    delete_staff,
    get_staff,
    list_staff,
    update_staff,
)


router = APIRouter(
    prefix="/staff",
    tags=["Staff"],
)


@router.get(
    "/",
    response_model=list[StaffResponse],
)
def get_staff_list(
    search: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    department_id: UUID | None = None,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
            "Nurse",
            "Receptionist",
        )
    ),
):
    return list_staff(
        db,
        search,
        status_filter,
        department_id,
        current_user=current_user,
    )


@router.get(
    "/{staff_id}",
    response_model=StaffResponse,
)
def get_staff_by_id(
    staff_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
            "Nurse",
            "Receptionist",
        )
    ),
):
    return get_staff(db, staff_id, current_user)


@router.post(
    "/",
    response_model=StaffResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_staff_endpoint(
    data: StaffCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
        )
    ),
):
    return create_staff(db, data, current_user)


@router.patch(
    "/{staff_id}",
    response_model=StaffResponse,
)
def update_staff_endpoint(
    staff_id: UUID,
    data: StaffUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
        )
    ),
):
    return update_staff(db, staff_id, data, current_user)


@router.delete(
    "/{staff_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_staff_endpoint(
    staff_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
        )
    ),
):
    delete_staff(db, staff_id, current_user)