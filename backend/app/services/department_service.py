
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.appointment import Appointment
from app.db.models.bed import Bed
from app.db.models.department import Department
from app.db.models.hospital import Hospital
from app.db.models.staff import Staff
from app.schemas.department import DepartmentCreate, DepartmentUpdate


def list_departments(
    db: Session,
    search: str = "",
) -> list[Department]:
    query = select(Department).order_by(Department.name)

    if search.strip():
        search_term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Department.name.ilike(search_term),
                Department.code.ilike(search_term),
                Department.description.ilike(search_term),
            )
        )

    return list(db.scalars(query).all())


def get_department(
    db: Session,
    department_id: UUID,
) -> Department:
    department = db.get(Department, department_id)

    if not department:
        raise AppException(
            message="Department not found.",
            status_code=404,
            code="DEPARTMENT_NOT_FOUND",
        )

    return department


def validate_hospital(
    db: Session,
    hospital_id: UUID | None,
) -> None:
    if hospital_id is None:
        return

    hospital = db.get(Hospital, hospital_id)

    if not hospital:
        raise AppException(
            message="Hospital not found.",
            status_code=404,
            code="HOSPITAL_NOT_FOUND",
        )


def create_department(
    db: Session,
    data: DepartmentCreate,
) -> Department:
    validate_hospital(db, data.hospital_id)

    existing = db.scalar(
        select(Department).where(
            or_(
                Department.name == data.name,
                Department.code == data.code,
            )
        )
    )

    if existing:
        raise AppException(
            message="Department name or code already exists.",
            status_code=409,
            code="DEPARTMENT_ALREADY_EXISTS",
        )

    department = Department(**data.model_dump())

    db.add(department)
    db.commit()
    db.refresh(department)

    return department


def update_department(
    db: Session,
    department_id: UUID,
    data: DepartmentUpdate,
) -> Department:
    department = get_department(db, department_id)
    update_data = data.model_dump(exclude_unset=True)

    if "hospital_id" in update_data:
        validate_hospital(db, update_data["hospital_id"])

    if "name" in update_data or "code" in update_data:
        duplicate_conditions = []

        if "name" in update_data:
            duplicate_conditions.append(
                Department.name == update_data["name"]
            )

        if "code" in update_data:
            duplicate_conditions.append(
                Department.code == update_data["code"]
            )

        duplicate = db.scalar(
            select(Department).where(
                Department.id != department_id,
                or_(*duplicate_conditions),
            )
        )

        if duplicate:
            raise AppException(
                message="Department name or code already exists.",
                status_code=409,
                code="DEPARTMENT_ALREADY_EXISTS",
            )

    for field, value in update_data.items():
        setattr(department, field, value)

    db.commit()
    db.refresh(department)

    return department


def _linked_record_count(
    db: Session,
    model,
    department_id: UUID,
) -> int:
    return int(
        db.scalar(
            select(func.count(model.id)).where(
                model.department_id == department_id
            )
        )
        or 0
    )


def delete_department(
    db: Session,
    department_id: UUID,
) -> None:
    department = get_department(db, department_id)

    linked_staff = _linked_record_count(
        db, Staff, department_id
    )
    linked_beds = _linked_record_count(
        db, Bed, department_id
    )
    linked_appointments = _linked_record_count(
        db, Appointment, department_id
    )

    if linked_staff or linked_beds or linked_appointments:
        raise AppException(
            message=(
                "This department cannot be deleted because it is still "
                f"linked to {linked_staff} staff record(s), "
                f"{linked_beds} bed record(s), and "
                f"{linked_appointments} appointment record(s). "
                "Reassign the linked records first."
            ),
            status_code=409,
            code="DEPARTMENT_IN_USE",
        )

    db.delete(department)
    db.commit()
