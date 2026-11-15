from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.department import Department
from app.db.models.staff import Staff
from app.schemas.staff import StaffCreate, StaffUpdate


def list_staff(
    db: Session,
    search: str = "",
    status: str = "",
    department_id: UUID | None = None,
) -> list[Staff]:
    query = select(Staff).order_by(Staff.full_name)

    if search.strip():
        search_term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Staff.full_name.ilike(search_term),
                Staff.staff_code.ilike(search_term),
                Staff.role.ilike(search_term),
            )
        )

    if status:
        query = query.where(Staff.status == status)

    if department_id:
        query = query.where(Staff.department_id == department_id)

    return list(db.scalars(query).all())


def get_staff(
    db: Session,
    staff_id: UUID,
) -> Staff:
    staff = db.get(Staff, staff_id)

    if not staff:
        raise AppException(
            "Staff member not found.",
            404,
            "STAFF_NOT_FOUND",
        )

    return staff


def validate_department(
    db: Session,
    department_id: UUID,
) -> None:
    if not db.get(Department, department_id):
        raise AppException(
            "Department not found.",
            404,
            "DEPARTMENT_NOT_FOUND",
        )


def create_staff(
    db: Session,
    data: StaffCreate,
) -> Staff:
    validate_department(db, data.department_id)

    existing = db.scalar(
        select(Staff).where(
            Staff.staff_code == data.staff_code
        )
    )

    if existing:
        raise AppException(
            "Staff code already exists.",
            409,
            "STAFF_CODE_ALREADY_EXISTS",
        )

    staff = Staff(**data.model_dump())

    db.add(staff)
    db.commit()
    db.refresh(staff)

    return staff


def update_staff(
    db: Session,
    staff_id: UUID,
    data: StaffUpdate,
) -> Staff:
    staff = get_staff(db, staff_id)
    update_data = data.model_dump(exclude_unset=True)

    if "department_id" in update_data:
        validate_department(
            db,
            update_data["department_id"],
        )

    if "staff_code" in update_data:
        duplicate = db.scalar(
            select(Staff).where(
                Staff.staff_code == update_data["staff_code"],
                Staff.id != staff_id,
            )
        )

        if duplicate:
            raise AppException(
                "Staff code already exists.",
                409,
                "STAFF_CODE_ALREADY_EXISTS",
            )

    for field, value in update_data.items():
        setattr(staff, field, value)

    db.commit()
    db.refresh(staff)

    return staff


def delete_staff(
    db: Session,
    staff_id: UUID,
) -> None:
    staff = get_staff(db, staff_id)

    db.delete(staff)
    db.commit()