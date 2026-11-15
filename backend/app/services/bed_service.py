from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.bed import Bed
from app.db.models.department import Department
from app.schemas.bed import BedCreate, BedUpdate


def list_beds(
    db: Session,
    search: str = "",
    status: str = "",
    department_id: UUID | None = None,
) -> list[Bed]:

    query = select(Bed).order_by(Bed.bed_code)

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


def get_bed(db: Session, bed_id: UUID) -> Bed:
    bed = db.get(Bed, bed_id)

    if not bed:
        raise AppException(
            "Bed not found.",
            404,
            "BED_NOT_FOUND",
        )

    return bed


def validate_department(db: Session, department_id: UUID) -> None:
    if not db.get(Department, department_id):
        raise AppException(
            "Department not found.",
            404,
            "DEPARTMENT_NOT_FOUND",
        )


def create_bed(db: Session, data: BedCreate) -> Bed:
    validate_department(db, data.department_id)

    existing = db.scalar(
        select(Bed).where(
            Bed.bed_code == data.bed_code
        )
    )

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
) -> Bed:

    bed = get_bed(db, bed_id)
    update_data = data.model_dump(exclude_unset=True)

    if "department_id" in update_data:
        validate_department(
            db,
            update_data["department_id"],
        )

    if "bed_code" in update_data:
        duplicate = db.scalar(
            select(Bed).where(
                Bed.bed_code == update_data["bed_code"],
                Bed.id != bed_id,
            )
        )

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


def delete_bed(db: Session, bed_id: UUID) -> None:
    bed = get_bed(db, bed_id)

    db.delete(bed)
    db.commit()