from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentResponse,
    AppointmentUpdate,
)
from app.services.appointment_service import (
    create_appointment,
    delete_appointment,
    get_appointment,
    list_appointments,
    update_appointment,
)


router = APIRouter(
    prefix="/appointments",
    tags=["Appointments"],
)


@router.get(
    "/",
    response_model=list[AppointmentResponse],
)
def get_appointments(
    status_filter: str = Query(
        default="",
        alias="status",
    ),
    department_id: UUID | None = None,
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
    return list_appointments(
        db,
        status_filter,
        department_id,
        patient_id,
    )


@router.get(
    "/{appointment_id}",
    response_model=AppointmentResponse,
)
def get_appointment_by_id(
    appointment_id: UUID,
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
    return get_appointment(
        db,
        appointment_id,
    )


@router.post(
    "/",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_appointment_endpoint(
    data: AppointmentCreate,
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
    return create_appointment(
        db,
        data,
    )


@router.patch(
    "/{appointment_id}",
    response_model=AppointmentResponse,
)
def update_appointment_endpoint(
    appointment_id: UUID,
    data: AppointmentUpdate,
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
    return update_appointment(
        db,
        appointment_id,
        data,
    )


@router.delete(
    "/{appointment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_appointment_endpoint(
    appointment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
        )
    ),
):
    delete_appointment(
        db,
        appointment_id,
    )