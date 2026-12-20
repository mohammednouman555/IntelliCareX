from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.db.models.hospital import Hospital
from app.db.models.resource_inventory import (
    PharmacyStock,
    SuppliesInventory,
)
from app.services.hospital_access import (
    apply_hospital_scope,
    hospital_id_for_user,
)


RESOURCE_MODELS = {
    "supplies": SuppliesInventory,
    "pharmacy": PharmacyStock,
}


def get_resource_model(resource_type: str):
    model = RESOURCE_MODELS.get(resource_type)

    if model is None:
        raise ValueError(f"Unsupported resource type: {resource_type}")

    return model


def _resource_not_found(resource_type: str):
    return AppException(
        f"{resource_type.replace('_', ' ').title()} record not found.",
        404,
        f"{resource_type.upper()}_NOT_FOUND",
    )


def _resolve_hospital_id(
    db: Session,
    current_user,
    requested_hospital_id: UUID | None,
) -> UUID:
    assigned_hospital_id = hospital_id_for_user(current_user)

    if current_user.role == "Admin":
        if requested_hospital_id is None:
            raise AppException(
                "Admin must select a hospital for this resource.",
                422,
                "HOSPITAL_SELECTION_REQUIRED",
            )

        hospital = db.get(Hospital, requested_hospital_id)

        if hospital is None:
            raise AppException(
                "Selected hospital does not exist.",
                404,
                "HOSPITAL_NOT_FOUND",
            )

        return hospital.id

    if requested_hospital_id is not None:
        if requested_hospital_id != assigned_hospital_id:
            raise AppException(
                "You cannot create records for another hospital.",
                403,
                "HOSPITAL_ACCESS_DENIED",
            )

    if assigned_hospital_id is None:
        raise AppException(
            "Your user account is not assigned to a hospital.",
            403,
            "HOSPITAL_ASSIGNMENT_REQUIRED",
        )

    return assigned_hospital_id


def list_resources(
    db: Session,
    resource_type: str,
    search: str = "",
    category: str = "",
    status_filter: str = "",
    current_user=None,
):
    model = get_resource_model(resource_type)

    statement = apply_hospital_scope(
        select(model),
        current_user,
        model.hospital_id,
    )

    if search.strip():
        search_term = f"%{search.strip()}%"

        statement = statement.where(
            or_(
                model.name.ilike(search_term),
                model.category.ilike(search_term),
                model.location.ilike(search_term),
            )
        )

    if category.strip():
        statement = statement.where(
            model.category == category.strip()
        )

    if status_filter.strip():
        statement = statement.where(
            model.status == status_filter.strip()
        )

    statement = statement.order_by(model.created_at.desc())

    return list(db.scalars(statement).all())


def get_resource(
    db: Session,
    resource_type: str,
    resource_id: UUID,
    current_user,
):
    model = get_resource_model(resource_type)

    statement = apply_hospital_scope(
        select(model).where(model.id == resource_id),
        current_user,
        model.hospital_id,
    )

    record = db.scalar(statement)

    if record is None:
        raise _resource_not_found(resource_type)

    return record


def create_resource(
    db: Session,
    resource_type: str,
    data,
    current_user,
):
    model = get_resource_model(resource_type)

    hospital_id = _resolve_hospital_id(
        db,
        current_user,
        data.hospital_id,
    )

    values = data.model_dump(exclude={"hospital_id"})

    record = model(
        **values,
        hospital_id=hospital_id,
    )

    db.add(record)
    db.commit()
    db.refresh(record)

    return record


def update_resource(
    db: Session,
    resource_type: str,
    resource_id: UUID,
    data,
    current_user,
):
    record = get_resource(
        db,
        resource_type,
        resource_id,
        current_user,
    )

    values = data.model_dump(exclude_unset=True)

    for field, value in values.items():
        if value is None:
            raise AppException(
                f"{field} cannot be null.",
                422,
                "INVALID_UPDATE",
            )

        setattr(record, field, value)

    db.commit()
    db.refresh(record)

    return record


def delete_resource(
    db: Session,
    resource_type: str,
    resource_id: UUID,
    current_user,
):
    record = get_resource(
        db,
        resource_type,
        resource_id,
        current_user,
    )

    db.delete(record)
    db.commit()