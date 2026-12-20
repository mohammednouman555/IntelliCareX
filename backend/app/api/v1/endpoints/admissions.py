from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.admission import (
    AdmissionCreate,
    AdmissionResponse,
    AdmissionUpdate,
)
from app.services.admission_service import (
    create_admission,
    delete_admission,
    get_admission,
    list_admissions,
    update_admission,
)


router = APIRouter(
    prefix="/admissions",
    tags=["Admissions"],
)


@router.get(
    "/",
    response_model=list[AdmissionResponse],
)
def get_admissions(
    status_filter: str = Query(
        default="",
        alias="status",
    ),
    patient_id: UUID | None = None,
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
    return list_admissions(
        db,
        status_filter,
        patient_id,
        current_user=current_user,
    )


@router.get(
    "/{admission_id}",
    response_model=AdmissionResponse,
)
def get_admission_by_id(
    admission_id: UUID,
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
    return get_admission(
        db,
        admission_id,
        current_user,
    )


@router.post(
    "/",
    response_model=AdmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_admission_endpoint(
    data: AdmissionCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
            "Nurse",
        )
    ),
):
    return create_admission(
        db,
        data,
        current_user,
    )


@router.patch(
    "/{admission_id}",
    response_model=AdmissionResponse,
)
def update_admission_endpoint(
    admission_id: UUID,
    data: AdmissionUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
            "Nurse",
        )
    ),
):
    return update_admission(
        db,
        admission_id,
        data,
        current_user,
    )


@router.delete(
    "/{admission_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_admission_endpoint(
    admission_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
        )
    ),
):
    delete_admission(
        db,
        admission_id,
        current_user,
    )