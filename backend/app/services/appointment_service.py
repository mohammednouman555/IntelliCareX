from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select, text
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
from app.services.hospital_access import (
    apply_hospital_scope,
    get_accessible_department,
    get_accessible_patient,
    require_same_hospital,
)

ALLOWED_APPOINTMENT_STATUSES = {
    "Scheduled",
    "Confirmed",
    "In Progress",
    "Completed",
    "Cancelled",
    "No Show",
}

ACTIVE_APPOINTMENT_STATUSES = (
    "Scheduled",
    "Confirmed",
    "In Progress",
)

APPOINTMENT_STATUS_TRANSITIONS = {
    "Scheduled": {
        "Confirmed",
        "Cancelled",
        "No Show",
    },
    "Confirmed": {
        "In Progress",
        "Cancelled",
        "No Show",
    },
    "In Progress": {
        "Completed",
    },
    "Completed": set(),
    "Cancelled": set(),
    "No Show": set(),
}

NO_SHOW_GRACE_PERIOD = timedelta(minutes=15)

def validate_appointment_status_transition(
    current_status: str,
    new_status: str,
    appointment_time: datetime,
) -> None:
    if new_status not in ALLOWED_APPOINTMENT_STATUSES:
        raise AppException(
            "Invalid appointment status.",
            422,
            "INVALID_APPOINTMENT_STATUS",
        )

    # Allow an unchanged status during ordinary appointment updates.
    if new_status == current_status:
        return

    allowed_transitions = APPOINTMENT_STATUS_TRANSITIONS.get(
        current_status,
        set(),
    )

    if new_status not in allowed_transitions:
        raise AppException(
            f"Appointment status cannot change from "
            f"'{current_status}' to '{new_status}'.",
            409,
            "INVALID_APPOINTMENT_STATUS_TRANSITION",
        )

    if new_status == "No Show":
        eligible_at = appointment_time + NO_SHOW_GRACE_PERIOD

        current_time = datetime.now(
            tz=appointment_time.tzinfo
        )

        if current_time < eligible_at:
            raise AppException(
                "An appointment can only be marked No Show "
                "15 minutes after its scheduled start time.",
                409,
                "NO_SHOW_GRACE_PERIOD_NOT_ELAPSED",
            )

def validate_references(
    db: Session,
    patient_id: UUID,
    doctor_id: UUID,
    department_id: UUID,
    current_user,
) -> Department:
    patient = get_accessible_patient(db, patient_id, current_user)

    doctor_statement = apply_hospital_scope(
        select(Staff)
        .join(Department, Staff.department_id == Department.id)
        .where(Staff.id == doctor_id),
        current_user,
        Department.hospital_id,
    )
    doctor = db.scalar(doctor_statement)

    if not doctor:
        raise AppException(
            "Doctor/staff member not found.",
            404,
            "STAFF_NOT_FOUND",
        )

    department = get_accessible_department(
        db, department_id, current_user
    )

    if doctor.department_id != department_id:
        raise AppException(
            "Doctor does not belong to the selected department.",
            400,
            "STAFF_DEPARTMENT_MISMATCH",
        )

    if (
        doctor.role.strip().casefold() != "doctor"
        or doctor.status.strip().casefold() != "active"
    ):
        raise AppException(
            "Selected staff member is not an active doctor.",
            400,
            "INVALID_DOCTOR",
        )

    require_same_hospital(
        patient.hospital_id,
        department.hospital_id,
    )

    return department


def ensure_no_appointment_conflict(
    db: Session,
    patient_id: UUID,
    doctor_id: UUID,
    appointment_time: datetime,
    duration_minutes: int,
    current_user,
    exclude_appointment_id: UUID | None = None,
    additional_patient_ids: set[UUID] | None = None,
    additional_doctor_ids: set[UUID] | None = None,
) -> None:
    appointment_end = (
        appointment_time
        + timedelta(minutes=duration_minutes)
    )

    # Include both existing and new scheduling resources.
    patient_ids = {patient_id}
    doctor_ids = {doctor_id}

    if additional_patient_ids:
        patient_ids.update(additional_patient_ids)

    if additional_doctor_ids:
        doctor_ids.update(additional_doctor_ids)

    # Acquire locks in a consistent order to reduce deadlock risk.
    lock_keys = sorted(
        {
            *[
                f"appointment:doctor:{item_id}"
                for item_id in doctor_ids
            ],
            *[
                f"appointment:patient:{item_id}"
                for item_id in patient_ids
            ],
        }
    )

    for lock_key in lock_keys:
        db.execute(
            text(
                """
                SELECT pg_advisory_xact_lock(
                    hashtextextended(:lock_key, 0)
                )
                """
            ),
            {"lock_key": lock_key},
        )

    query = (
        select(Appointment)
        .join(
            Department,
            Appointment.department_id == Department.id,
        )
        .where(
            Appointment.status.in_(
                ACTIVE_APPOINTMENT_STATUSES
            ),
            Appointment.appointment_time < appointment_end,
            (
                Appointment.appointment_time
                + text(
                    "make_interval(mins => appointments.duration_minutes)"
                )
            ) > appointment_time,
        )
    )

    query = apply_hospital_scope(
        query,
        current_user,
        Department.hospital_id,
    )

    query = query.where(
        or_(
            Appointment.doctor_id == doctor_id,
            Appointment.patient_id == patient_id,
        )
    )

    if exclude_appointment_id is not None:
        query = query.where(
            Appointment.id != exclude_appointment_id
        )

    conflicting_appointment = db.scalar(query)

    if conflicting_appointment:
        if conflicting_appointment.doctor_id == doctor_id:
            message = (
                "This doctor already has an overlapping appointment."
            )
        else:
            message = (
                "This patient already has an overlapping appointment."
            )

        raise AppException(
            message,
            409,
            "APPOINTMENT_CONFLICT",
        )




def get_authorized_doctor_staff_id(
    db: Session,
    current_user,
) -> UUID:
    """Return the valid linked Staff ID for a Doctor account."""

    if current_user.staff_id is None or current_user.hospital_id is None:
        raise AppException(
            "Doctor account has no valid Staff association.",
            403,
            "DOCTOR_STAFF_ASSOCIATION_REQUIRED",
        )

    statement = (
        select(Staff.id)
        .join(Department, Staff.department_id == Department.id)
        .where(
            Staff.id == current_user.staff_id,
            Staff.role == "Doctor",
            Department.hospital_id == current_user.hospital_id,
        )
    )

    staff_id = db.scalar(statement)

    if staff_id is None:
        raise AppException(
            "Doctor account has an invalid Staff association.",
            403,
            "INVALID_DOCTOR_STAFF_ASSOCIATION",
        )

    return staff_id


def list_appointments(
    db: Session,
    status: str = "",
    department_id: UUID | None = None,
    patient_id: UUID | None = None,
    *,
    current_user,
) -> list[Appointment]:
    if status and status not in ALLOWED_APPOINTMENT_STATUSES:
        raise AppException(
            "Invalid appointment status filter.",
            422,
            "INVALID_APPOINTMENT_STATUS",
        )
    query = apply_hospital_scope(
        select(Appointment)
        .join(Patient, Appointment.patient_id == Patient.id)
        .join(Staff, Appointment.doctor_id == Staff.id)
        .join(Department, Appointment.department_id == Department.id)
        .where(Staff.department_id == Appointment.department_id)
        .order_by(Appointment.appointment_time),
        current_user,
        Department.hospital_id,
    )
    hospital_id = current_user.hospital_id
    if current_user.role != "Admin":
        query = query.where(Patient.hospital_id == hospital_id)
    if current_user.role == "Doctor":
        doctor_staff_id = get_authorized_doctor_staff_id(
            db,
            current_user,
        )
        query = query.where(
            Appointment.doctor_id == doctor_staff_id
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
    current_user,
    *,
    for_update: bool = False,
) -> Appointment:
    query = apply_hospital_scope(
        select(Appointment)
        .join(Patient, Appointment.patient_id == Patient.id)
        .join(Staff, Appointment.doctor_id == Staff.id)
        .join(Department, Appointment.department_id == Department.id)
        .where(
            Appointment.id == appointment_id,
            Staff.department_id == Appointment.department_id,
        ),
        current_user,
        Department.hospital_id,
    )
    if current_user.role != "Admin":
        query = query.where(Patient.hospital_id == current_user.hospital_id)
    if current_user.role == "Doctor":
        doctor_staff_id = get_authorized_doctor_staff_id(
            db,
            current_user,
        )
        query = query.where(
            Appointment.doctor_id == doctor_staff_id
        )
    if for_update:
        query = (
            query
            .with_for_update(of=Appointment)
            .execution_options(populate_existing=True)
        )

    appointment = db.scalar(query)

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
    current_user,
) -> Appointment:
    if current_user.role == "Doctor":
        doctor_staff_id = get_authorized_doctor_staff_id(
            db,
            current_user,
        )

        if data.doctor_id != doctor_staff_id:
            raise AppException(
                "Doctors can create appointments only for themselves.",
                403,
                "DOCTOR_APPOINTMENT_ASSIGNMENT_FORBIDDEN",
            )
    validate_references(
        db,
        data.patient_id,
        data.doctor_id,
        data.department_id,
        current_user,
    )
    if data.status != "Scheduled":
        raise AppException(
            "New appointments must start with Scheduled status.",
            422,
            "INVALID_INITIAL_APPOINTMENT_STATUS",
        )

    if data.status in ACTIVE_APPOINTMENT_STATUSES:
        ensure_no_appointment_conflict(
            db=db,
            patient_id=data.patient_id,
            doctor_id=data.doctor_id,
            appointment_time=data.appointment_time,
            duration_minutes=data.duration_minutes,
            current_user=current_user,
        )

    appointment = Appointment(
        **data.model_dump()
    )

    db.add(appointment)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(appointment)

    return appointment


def update_appointment(
    db: Session,
    appointment_id: UUID,
    data: AppointmentUpdate,
    current_user,
) -> Appointment:
    appointment = get_appointment(
        db,
        appointment_id,
        current_user,
        for_update=True,
    )
    existing_department = get_accessible_department(
        db, appointment.department_id, current_user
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
    if current_user.role == "Doctor":
        doctor_staff_id = get_authorized_doctor_staff_id(
            db,
            current_user,
        )

        if doctor_id != doctor_staff_id:
            raise AppException(
                "Doctors can update only appointments assigned to themselves.",
                403,
                "DOCTOR_APPOINTMENT_ASSIGNMENT_FORBIDDEN",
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

    if "status" in update_data and new_status is None:
        raise AppException(
            "Appointment status cannot be null.",
            422,
            "INVALID_APPOINTMENT_STATUS",
        )

    validate_appointment_status_transition(
        current_status=appointment.status,
        new_status=new_status,
        appointment_time=new_time,
    )

    new_duration = update_data.get(
        "duration_minutes",
        appointment.duration_minutes,
    )

    requested_department = validate_references(
        db,
        patient_id,
        doctor_id,
        department_id,
        current_user,
    )
    require_same_hospital(
        existing_department.hospital_id,
        requested_department.hospital_id,
    )

    if new_status in ACTIVE_APPOINTMENT_STATUSES:
        ensure_no_appointment_conflict(
            db=db,
            patient_id=patient_id,
            doctor_id=doctor_id,
            appointment_time=new_time,
            duration_minutes=new_duration,
            current_user=current_user,
            exclude_appointment_id=appointment_id,
            additional_patient_ids={
                appointment.patient_id
            },
            additional_doctor_ids={
                appointment.doctor_id
            },
        )

    for field, value in update_data.items():
        setattr(appointment, field, value)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(appointment)

    return appointment


def delete_appointment(
    db: Session,
    appointment_id: UUID,
    current_user,
) -> None:
    appointment = get_appointment(
        db,
        appointment_id,
        current_user,
    )

    db.delete(appointment)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
