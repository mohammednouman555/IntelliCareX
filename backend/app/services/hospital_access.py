from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.department import Department
from app.db.models.patient import Patient

if TYPE_CHECKING:
    from app.db.models.user import User


def hospital_id_for_user(current_user: "User") -> UUID | None:
    if current_user.role == "Admin":
        return None
    if current_user.hospital_id is None:
        raise AppException(
            "Your user account is not assigned to a hospital.",
            403,
            "HOSPITAL_ASSIGNMENT_REQUIRED",
        )
    return current_user.hospital_id


def apply_hospital_scope(statement, current_user: "User", hospital_column):
    hospital_id = hospital_id_for_user(current_user)
    if hospital_id is not None:
        statement = statement.where(hospital_column == hospital_id)
    return statement


def get_accessible_department(
    db: Session,
    department_id: UUID,
    current_user: "User",
) -> Department:
    statement = apply_hospital_scope(
        select(Department).where(Department.id == department_id),
        current_user,
        Department.hospital_id,
    )
    department = db.scalar(statement)
    if department is None:
        raise AppException(
            "Department not found.",
            404,
            "DEPARTMENT_NOT_FOUND",
        )
    return department


def get_accessible_patient(
    db: Session,
    patient_id: UUID,
    current_user: "User",
    *,
    lock: bool = False,
) -> Patient:
    statement = apply_hospital_scope(
        select(Patient).where(Patient.id == patient_id),
        current_user,
        Patient.hospital_id,
    )
    if lock:
        statement = statement.with_for_update()
    patient = db.scalar(statement)
    if patient is None:
        raise AppException(
            "Patient not found.",
            404,
            "PATIENT_NOT_FOUND",
        )
    return patient


def require_same_hospital(
    existing_hospital_id: UUID | None,
    requested_hospital_id: UUID | None,
) -> None:
    if existing_hospital_id != requested_hospital_id:
        raise AppException(
            "Records must remain assigned to the same hospital.",
            422,
            "HOSPITAL_TRANSFER_NOT_ALLOWED",
        )
