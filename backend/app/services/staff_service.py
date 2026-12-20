from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.department import Department
from app.db.models.staff import Staff
from app.schemas.staff import StaffCreate, StaffUpdate
from app.db.models.user import User
from app.services.hospital_access import (
    apply_hospital_scope,
    get_accessible_department,
    require_same_hospital,
)


def list_staff(
    db: Session,
    search: str = "",
    status: str = "",
    department_id: UUID | None = None,
    *,
    current_user,
) -> list[Staff]:
    query = apply_hospital_scope(
        select(Staff)
        .join(Department, Staff.department_id == Department.id)
        .order_by(Staff.full_name),
        current_user,
        Department.hospital_id,
    )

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
    current_user,
) -> Staff:
    statement = apply_hospital_scope(
        select(Staff)
        .join(Department, Staff.department_id == Department.id)
        .where(Staff.id == staff_id),
        current_user,
        Department.hospital_id,
    )
    staff = db.scalar(statement)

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
    current_user,
) -> Department:
    return get_accessible_department(db, department_id, current_user)


def create_staff(
    db: Session,
    data: StaffCreate,
    current_user,
) -> Staff:
    department = validate_department(db, data.department_id, current_user)
    hospital_id = department.hospital_id
    existing_query = (
        select(Staff)
        .join(Department, Staff.department_id == Department.id)
        .where(Staff.staff_code == data.staff_code)
    )
    if current_user.role != "Admin":
        existing_query = existing_query.where(
            Department.hospital_id == hospital_id
        )
    existing = db.scalar(existing_query)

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
    current_user,
) -> Staff:
    staff = get_staff(db, staff_id, current_user)
    update_data = data.model_dump(exclude_unset=True)
    if (
        "role" in update_data
        and update_data["role"] != "Doctor"
    ):
        linked_user = db.scalar(
            select(User).where(User.staff_id == staff_id)
        )

        if linked_user is not None:
            raise AppException(
                "Cannot change the role of Staff linked to a User account.",
                409,
                "LINKED_STAFF_ROLE_CHANGE_NOT_ALLOWED",
            )

    if "department_id" in update_data:
        old_department = get_accessible_department(
            db, staff.department_id, current_user
        )
        new_department = validate_department(
            db,
            update_data["department_id"],
            current_user,
        )
        require_same_hospital(
            old_department.hospital_id,
            new_department.hospital_id,
        )

    if "staff_code" in update_data:
        duplicate_query = (
            select(Staff)
            .join(Department, Staff.department_id == Department.id)
            .where(
                Staff.staff_code == update_data["staff_code"],
                Staff.id != staff_id,
            )
        )
        old_department = get_accessible_department(
            db, staff.department_id, current_user
        )
        if current_user.role != "Admin":
            duplicate_query = duplicate_query.where(
                Department.hospital_id == old_department.hospital_id
            )
        duplicate = db.scalar(duplicate_query)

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
    current_user,
) -> None:
    staff = get_staff(db, staff_id, current_user)
    linked_user = db.scalar(
        select(User).where(User.staff_id == staff_id)
    )

    if linked_user is not None:
        raise AppException(
            "Cannot delete Staff linked to a User account.",
            409,
            "LINKED_STAFF_DELETE_NOT_ALLOWED",
        )

    db.delete(staff)
    db.commit()