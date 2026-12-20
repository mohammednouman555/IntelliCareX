from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.bed import Bed
from app.db.models.department import Department
from app.schemas.bed import BedCreate, BedUpdate
from app.services.hospital_access import (
    apply_hospital_scope,
    get_accessible_department,
    require_same_hospital,
)


def list_beds(
    db: Session,
    search: str = "",
    status: str = "",
    department_id: UUID | None = None,
    *,
    current_user,
) -> list[Bed]:

    query = apply_hospital_scope(
        select(Bed)
        .join(Department, Bed.department_id == Department.id)
        .order_by(Bed.bed_code),
        current_user,
        Department.hospital_id,
    )

    if search.strip():
        search_term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Bed.bed_code.ilike(search_term),
                Bed.ward.ilike(search_term),
                Bed.bed_type.ilike(search_term),
            )
        )

    if status:
        query = query.where(Bed.status == status)

    if department_id:
        query = query.where(Bed.department_id == department_id)

    return list(db.scalars(query).all())


def get_bed(db: Session, bed_id: UUID, current_user) -> Bed:
    statement = apply_hospital_scope(
        select(Bed)
        .join(Department, Bed.department_id == Department.id)
        .where(Bed.id == bed_id),
        current_user,
        Department.hospital_id,
    )
    bed = db.scalar(statement)

    if not bed:
        raise AppException(
            "Bed not found.",
            404,
            "BED_NOT_FOUND",
        )

    return bed


def validate_department(
    db: Session,
    department_id: UUID,
    current_user,
) -> Department:
    return get_accessible_department(db, department_id, current_user)


def create_bed(db: Session, data: BedCreate, current_user) -> Bed:
    department = validate_department(db, data.department_id, current_user)
    hospital_id = department.hospital_id
    existing_query = (
        select(Bed)
        .join(Department, Bed.department_id == Department.id)
        .where(Bed.bed_code == data.bed_code)
    )
    if current_user.role != "Admin":
        existing_query = existing_query.where(
            Department.hospital_id == hospital_id
        )
    existing = db.scalar(existing_query)

    if existing:
        raise AppException(
            "Bed code already exists.",
            409,
            "BED_CODE_ALREADY_EXISTS",
        )

    bed = Bed(**data.model_dump())

    db.add(bed)
    db.commit()
    db.refresh(bed)

    return bed


def update_bed(
    db: Session,
    bed_id: UUID,
    data: BedUpdate,
    current_user,
) -> Bed:

    bed = get_bed(db, bed_id, current_user)
    update_data = data.model_dump(exclude_unset=True)

    if "department_id" in update_data:
        old_department = get_accessible_department(
            db, bed.department_id, current_user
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

    if "bed_code" in update_data:
        duplicate_query = (
            select(Bed)
            .join(Department, Bed.department_id == Department.id)
            .where(
                Bed.bed_code == update_data["bed_code"],
                Bed.id != bed_id,
            )
        )
        old_department = get_accessible_department(
            db, bed.department_id, current_user
        )
        if current_user.role != "Admin":
            duplicate_query = duplicate_query.where(
                Department.hospital_id == old_department.hospital_id
            )
        duplicate = db.scalar(duplicate_query)

        if duplicate:
            raise AppException(
                "Bed code already exists.",
                409,
                "BED_CODE_ALREADY_EXISTS",
            )

    for field, value in update_data.items():
        setattr(bed, field, value)

    db.commit()
    db.refresh(bed)

    return bed


def delete_bed(db: Session, bed_id: UUID, current_user) -> None:
    bed = get_bed(db, bed_id, current_user)

    db.delete(bed)
    db.commit()