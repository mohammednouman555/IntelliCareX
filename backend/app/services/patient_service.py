from uuid import UUID

from sqlalchemy import false, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.hospital import Hospital
from app.db.models.patient import Patient
from app.schemas.patient import PatientCreate, PatientUpdate



class DuplicatePatientCodeError(Exception):
    pass


class PatientAccessError(Exception):
    pass


class InvalidHospitalAssignmentError(Exception):
    pass


def _apply_hospital_scope(
    statement,
    user_role: str,
    user_hospital_id: UUID | None,
):
    """Restrict non-Admin users to their assigned hospital."""
    if user_role == "Admin":
        return statement

    if user_hospital_id is None:
        return statement.where(false())

    return statement.where(Patient.hospital_id == user_hospital_id)


def _can_access_patient(
    patient: Patient,
    user_role: str,
    user_hospital_id: UUID | None,
) -> bool:
    """Check whether a user can access a specific patient."""
    if user_role == "Admin":
        return True

    return (
        user_hospital_id is not None
        and patient.hospital_id == user_hospital_id
    )


def list_patients(
    db: Session,
    search: str | None = None,
    status: str | None = None,
    user_role: str = "",
    user_hospital_id: UUID | None = None,
) -> list[Patient]:
    statement = select(Patient).order_by(Patient.created_at.desc())

    statement = _apply_hospital_scope(
        statement,
        user_role,
        user_hospital_id,
    )

    if search and search.strip():
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Patient.patient_code.ilike(term),
                Patient.full_name.ilike(term),
            )
        )

    if status and status.strip():
        statement = statement.where(Patient.status == status.strip())

    return list(db.scalars(statement).all())


def get_patient(
    db: Session,
    patient_id: UUID,
    user_role: str = "",
    user_hospital_id: UUID | None = None,
) -> Patient | None:
    statement = select(Patient).where(Patient.id == patient_id)

    statement = _apply_hospital_scope(
        statement,
        user_role,
        user_hospital_id,
    )

    return db.scalar(statement)


def create_patient(
    db: Session,
    data: PatientCreate,
    user_role: str = "",
    user_hospital_id: UUID | None = None,
) -> Patient:
    if user_role != "Admin" and user_hospital_id is None:
        raise PatientAccessError(
            "An assigned hospital is required to create patients."
        )

    # Non-Admins are always assigned to their own hospital.
    # Only Admins may choose a hospital explicitly.
    assigned_hospital_id = (
        data.hospital_id if user_role == "Admin"
        else user_hospital_id
    )

    if assigned_hospital_id is not None:
        hospital = db.get(Hospital, assigned_hospital_id)
        if hospital is None:
            raise InvalidHospitalAssignmentError(
                "The selected hospital does not exist."
            )

    existing = db.scalar(
        select(Patient).where(
            Patient.patient_code == data.patient_code
        )
    )
    if existing:
        raise DuplicatePatientCodeError

    patient_data = data.model_dump(exclude={"hospital_id"})

    patient = Patient(
        **patient_data,
        hospital_id=assigned_hospital_id,
    )

    db.add(patient)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicatePatientCodeError from exc

    db.refresh(patient)
    return patient


def update_patient(
    db: Session,
    patient: Patient,
    data: PatientUpdate,
    user_role: str = "",
    user_hospital_id: UUID | None = None,
) -> Patient:
    if not _can_access_patient(
        patient,
        user_role,
        user_hospital_id,
    ):
        raise PatientAccessError(
            "You do not have access to this patient's record."
        )

    changes = data.model_dump(exclude_unset=True)

    if "patient_code" in changes:
        existing = db.scalar(
            select(Patient).where(
                Patient.patient_code == changes["patient_code"],
                Patient.id != patient.id,
            )
        )
        if existing:
            raise DuplicatePatientCodeError

    for field, value in changes.items():
        setattr(patient, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicatePatientCodeError from exc

    db.refresh(patient)
    return patient


def delete_patient(
    db: Session,
    patient: Patient,
    user_role: str = "",
    user_hospital_id: UUID | None = None,
) -> None:
    if not _can_access_patient(
        patient,
        user_role,
        user_hospital_id,
    ):
        raise PatientAccessError(
            "You do not have access to this patient's record."
        )


    db.delete(patient)
    db.commit()
