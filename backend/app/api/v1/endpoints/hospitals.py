
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.hospital import HospitalCreate, HospitalResponse
from app.services.hospital_service import create_hospital, list_hospitals


router = APIRouter(prefix="/hospitals", tags=["Hospitals"])


@router.get("/", response_model=list[HospitalResponse])
def get_hospitals(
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
    return list_hospitals(db, current_user)


@router.post(
    "/",
    response_model=HospitalResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_endpoint(
    hospital_data: HospitalCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Admin")),
):
    try:
        return create_hospital(db, hospital_data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A hospital with this code already exists",
        ) from exc
