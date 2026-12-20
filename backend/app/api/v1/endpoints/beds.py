from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.bed import (
    BedCreate,
    BedResponse,
    BedUpdate,
)
from app.services.bed_service import (
    create_bed,
    delete_bed,
    get_bed,
    list_beds,
    update_bed,
)


router = APIRouter(
    prefix="/beds",
    tags=["Beds"],
)


@router.get(
    "/",
    response_model=list[BedResponse],
)
def get_beds(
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
    return list_beds(
        db,
        search,
        status_filter,
        department_id,
        current_user=current_user,
    )


@router.get(
    "/{bed_id}",
    response_model=BedResponse,
)
def get_bed_by_id(
    bed_id: UUID,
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
    return get_bed(db, bed_id, current_user)


@router.post(
    "/",
    response_model=BedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_bed_endpoint(
    data: BedCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Nurse",
        )
    ),
):
    return create_bed(db, data, current_user)


@router.patch(
    "/{bed_id}",
    response_model=BedResponse,
)
def update_bed_endpoint(
    bed_id: UUID,
    data: BedUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Nurse",
        )
    ),
):
    return update_bed(db, bed_id, data, current_user)


@router.delete(
    "/{bed_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_bed_endpoint(
    bed_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
        )
    ),
):
    delete_bed(db, bed_id, current_user)