from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.hospital import Hospital
from app.db.models.medical_equipment import MedicalEquipment
from app.schemas.medical_equipment import (
    MedicalEquipmentCreate,
    MedicalEquipmentUpdate,
)
from app.services.hospital_access import (
    apply_hospital_scope,
    hospital_id_for_user,
)


def list_medical_equipment(
    db: Session,
    search: str = "",
    category: str = "",
    status: str = "",
    *,
    current_user,
) -> list[MedicalEquipment]:

    query = apply_hospital_scope(
        select(MedicalEquipment).order_by(MedicalEquipment.name),
        current_user,
        MedicalEquipment.hospital_id,
    )

    if search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                MedicalEquipment.name.ilike(term),
                MedicalEquipment.category.ilike(term),
                MedicalEquipment.location.ilike(term),
            )
        )

    if category:
        query = query.where(MedicalEquipment.category == category)

    if status:
        query = query.where(MedicalEquipment.status == status)

    return list(db.scalars(query).all())


def get_medical_equipment(
    db: Session,
    equipment_id: UUID,
    current_user,
) -> MedicalEquipment:

    statement = apply_hospital_scope(
        select(MedicalEquipment).where(
            MedicalEquipment.id == equipment_id
        ),
        current_user,
        MedicalEquipment.hospital_id,
    )

    equipment = db.scalar(statement)

    if not equipment:
        raise AppException(
            "Medical equipment not found.",
            404,
            "MEDICAL_EQUIPMENT_NOT_FOUND",
        )

    return equipment


def create_medical_equipment(
    db: Session,
    data: MedicalEquipmentCreate,
    current_user,
) -> MedicalEquipment:

    user_hospital_id = hospital_id_for_user(current_user)

    if user_hospital_id is not None:
        if (
            data.hospital_id is not None
            and data.hospital_id != user_hospital_id
        ):
            raise AppException(
                "Hospital not found.",
                404,
                "HOSPITAL_NOT_FOUND",
            )

        hospital_id = user_hospital_id

    else:
        hospital_id = data.hospital_id

    if hospital_id is None:
        raise AppException(
            "Hospital selection is required.",
            422,
            "HOSPITAL_REQUIRED",
        )

    hospital = db.get(Hospital, hospital_id)

    if not hospital:
        raise AppException(
            "Hospital not found.",
            404,
            "HOSPITAL_NOT_FOUND",
        )

    equipment = MedicalEquipment(
        **data.model_dump(exclude={"hospital_id"}),
        hospital_id=hospital_id,
    )

    db.add(equipment)
    db.commit()
    db.refresh(equipment)

    return equipment


def update_medical_equipment(
    db: Session,
    equipment_id: UUID,
    data: MedicalEquipmentUpdate,
    current_user,
) -> MedicalEquipment:

    equipment = get_medical_equipment(
        db,
        equipment_id,
        current_user,
    )

    update_data = data.model_dump(exclude_unset=True)

    if any(value is None for value in update_data.values()):
        raise AppException(
            "Update fields cannot be null.",
            422,
            "INVALID_UPDATE",
        )

    for field, value in update_data.items():
        setattr(equipment, field, value)

    db.commit()
    db.refresh(equipment)

    return equipment


def delete_medical_equipment(
    db: Session,
    equipment_id: UUID,
    current_user,
) -> None:

    equipment = get_medical_equipment(
        db,
        equipment_id,
        current_user,
    )

    db.delete(equipment)
    db.commit()