from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.appointment import Appointment
from app.db.models.department import Department
from app.db.models.patient import Patient
from app.db.models.staff import Staff
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentUpdate,
)


ACTIVE_APPOINTMENT_STATUSES = ("Scheduled", "Confirmed")


def validate_references(
    db: Session,
    patient_id: UUID,
    doctor_id: UUID,
    department_id: UUID,
) -> None:
    if not db.get(Patient, patient_id):
        raise AppException(
            "Patient not found.",
            404,
            "PATIENT_NOT_FOUND",
        )

    doctor = db.get(Staff, doctor_id)

    if not doctor:
        raise AppException(
            "Doctor/staff member not found.",
            404,
            "STAFF_NOT_FOUND",
        )

    if not db.get(Department, department_id):
        raise AppException(
            "Department not found.",
            404,
            "DEPARTMENT_NOT_FOUND",
        )

    if doctor.department_id != department_id:
        raise AppException(
            "Doctor does not belong to the selected department.",
            400,
            "STAFF_DEPARTMENT_MISMATCH",
        )


def ensure_no_appointment_conflict(
    db: Session,
    doctor_id: UUID,
    appointment_time: datetime,
    exclude_appointment_id: UUID | None = None,
) -> None:
    query = select(Appointment).where(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_time == appointment_time,
        Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
    )

    if exclude_appointment_id is not None:
        query = query.where(
            Appointment.id != exclude_appointment_id
        )

    if db.scalar(query):
        raise AppException(
            "This doctor already has an appointment at the selected time.",
            409,
            "APPOINTMENT_CONFLICT",
        )


def list_appointments(
    db: Session,
    status: str = "",
    department_id: UUID | None = None,
    patient_id: UUID | None = None,
) -> list[Appointment]:
    query = select(Appointment).order_by(
        Appointment.appointment_time
    )

    if status:
        query = query.where(
            Appointment.status == status
        )

    if department_id:
        query = query.where(
            Appointment.department_id == department_id
        )

    if patient_id:
        query = query.where(
            Appointment.patient_id == patient_id
        )

    return list(db.scalars(query).all())


def get_appointment(
    db: Session,
    appointment_id: UUID,
) -> Appointment:
    appointment = db.get(
        Appointment,
        appointment_id,
    )

    if not appointment:
        raise AppException(
            "Appointment not found.",
            404,
            "APPOINTMENT_NOT_FOUND",
        )

    return appointment


def create_appointment(
    db: Session,
    data: AppointmentCreate,
) -> Appointment:
    validate_references(
        db,
        data.patient_id,
        data.doctor_id,
        data.department_id,
    )

    if data.status in ACTIVE_APPOINTMENT_STATUSES:
        ensure_no_appointment_conflict(
            db,
            data.doctor_id,
            data.appointment_time,
        )

    appointment = Appointment(
        **data.model_dump()
    )

    db.add(appointment)
    db.commit()
    db.refresh(appointment)

    return appointment


def update_appointment(
    db: Session,
    appointment_id: UUID,
    data: AppointmentUpdate,
) -> Appointment:
    appointment = get_appointment(
        db,
        appointment_id,
    )

    update_data = data.model_dump(
        exclude_unset=True
    )

    patient_id = update_data.get(
        "patient_id",
        appointment.patient_id,
    )

    doctor_id = update_data.get(
        "doctor_id",
        appointment.doctor_id,
    )

    department_id = update_data.get(
        "department_id",
        appointment.department_id,
    )

    new_time = update_data.get(
        "appointment_time",
        appointment.appointment_time,
    )

    new_status = update_data.get(
        "status",
        appointment.status,
    )

    validate_references(
        db,
        patient_id,
        doctor_id,
        department_id,
    )

    if new_status in ACTIVE_APPOINTMENT_STATUSES:
        ensure_no_appointment_conflict(
            db,
            doctor_id,
            new_time,
            exclude_appointment_id=appointment_id,
        )

    for field, value in update_data.items():
        setattr(appointment, field, value)

    db.commit()
    db.refresh(appointment)

    return appointment


def delete_appointment(
    db: Session,
    appointment_id: UUID,
) -> None:
    appointment = get_appointment(
        db,
        appointment_id,
    )

    db.delete(appointment)
    db.commit()
