from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.patient import PatientCreate, PatientResponse, PatientUpdate
from app.services import patient_service


router = APIRouter(prefix="/patients", tags=["Patients"])


PATIENT_READ_ROLES = (
    "Admin",
    "HospitalAdmin",
    "Doctor",
    "Nurse",
    "Receptionist",
)

PATIENT_UPDATE_ROLES = (
    "Admin",
    "HospitalAdmin",
    "Doctor",
    "Nurse",
)

PATIENT_DELETE_ROLES = (
    "Admin",
    "HospitalAdmin",
)


def ensure_hospital_assigned(current_user) -> None:
    """Require a hospital assignment for non-Admin users."""
    if current_user.role != "Admin" and current_user.hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a hospital.",
        )


@router.get("/", response_model=list[PatientResponse])
def read_patients(
    search: str | None = Query(default=None, max_length=100),
    patient_status: str | None = Query(
        default=None,
        alias="status",
        max_length=30,
    ),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*PATIENT_READ_ROLES)),
):
    ensure_hospital_assigned(current_user)

    return patient_service.list_patients(
        db=db,
        search=search,
        status=patient_status,
        user_role=current_user.role,
        user_hospital_id=current_user.hospital_id,
    )


@router.post(
    "/",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_patient(
    data: PatientCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*PATIENT_READ_ROLES)),
):
    ensure_hospital_assigned(current_user)

    try:
        return patient_service.create_patient(
            db=db,
            data=data,
            user_role=current_user.role,
            user_hospital_id=current_user.hospital_id,
        )
    except patient_service.InvalidHospitalAssignmentError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    except patient_service.DuplicatePatientCodeError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A patient with this patient code already exists.",
        )
    except patient_service.PatientAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        )


@router.get("/{patient_id}", response_model=PatientResponse)
def read_patient(
    patient_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*PATIENT_READ_ROLES)),
):
    ensure_hospital_assigned(current_user)

    patient = patient_service.get_patient(
        db=db,
        patient_id=patient_id,
        user_role=current_user.role,
        user_hospital_id=current_user.hospital_id,
    )

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found.",
        )

    return patient


@router.patch("/{patient_id}", response_model=PatientResponse)
def edit_patient(
    patient_id: UUID,
    data: PatientUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*PATIENT_UPDATE_ROLES)),
):
    ensure_hospital_assigned(current_user)

    patient = patient_service.get_patient(
        db=db,
        patient_id=patient_id,
        user_role=current_user.role,
        user_hospital_id=current_user.hospital_id,
    )

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found.",
        )

    try:
        return patient_service.update_patient(
            db=db,
            patient=patient,
            data=data,
            user_role=current_user.role,
            user_hospital_id=current_user.hospital_id,
        )
    except patient_service.DuplicatePatientCodeError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A patient with this patient code already exists.",
        )
    except patient_service.PatientAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        )


@router.delete(
    "/{patient_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_patient(
    patient_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*PATIENT_DELETE_ROLES)),
):
    ensure_hospital_assigned(current_user)

    patient = patient_service.get_patient(
        db=db,
        patient_id=patient_id,
        user_role=current_user.role,
        user_hospital_id=current_user.hospital_id,
    )

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found.",
        )

    patient_service.delete_patient(
        db=db,
        patient=patient,
        user_role=current_user.role,
        user_hospital_id=current_user.hospital_id,
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
