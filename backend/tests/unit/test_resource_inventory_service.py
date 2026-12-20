from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.exceptions import AppException
from app.schemas.resource_inventory import (
    PharmacyStockCreate,
    PharmacyStockUpdate,
    SuppliesInventoryCreate,
    SuppliesInventoryUpdate,
)
from app.services import resource_inventory_service


RESOURCE_TYPES = [
    ("supplies", SuppliesInventoryCreate, SuppliesInventoryUpdate),
    ("pharmacy", PharmacyStockCreate, PharmacyStockUpdate),
]


def make_user(role="Doctor", hospital_id=None):
    return SimpleNamespace(
        role=role,
        hospital_id=hospital_id,
    )


def make_resource(hospital_id):
    return SimpleNamespace(
        id=uuid4(),
        hospital_id=hospital_id,
        name="Surgical Gloves",
        category="Medical Supplies",
        quantity=100,
        unit="Boxes",
        location="Central Store",
        status="Available",
        notes=None,
    )


def make_resource_data(schema, hospital_id=None):
    return schema(
        name="Surgical Gloves",
        category="Medical Supplies",
        quantity=100,
        unit="Boxes",
        location="Central Store",
        status="Available",
        hospital_id=hospital_id,
    )


# ---------------------------------------------------------
# LISTING AND HOSPITAL ISOLATION
# ---------------------------------------------------------


@pytest.mark.parametrize("resource_type,_,__", RESOURCE_TYPES)
def test_list_returns_records_scoped_to_users_hospital(
    resource_type, _, __
):
    hospital_id = uuid4()
    rows = [make_resource(hospital_id)]

    db = MagicMock()
    db.scalars.return_value.all.return_value = rows

    result = resource_inventory_service.list_resources(
        db,
        resource_type,
        current_user=make_user(hospital_id=hospital_id),
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile()

    assert result == rows
    assert f"{resource_type}_inventory.hospital_id" in str(compiled) \
        if resource_type == "supplies" else "pharmacy_stock.hospital_id" in str(compiled)

    assert hospital_id in compiled.params.values()


@pytest.mark.parametrize("resource_type,_,__", RESOURCE_TYPES)
def test_admin_listing_is_not_restricted_to_one_hospital(
    resource_type, _, __
):
    hospital_id = uuid4()

    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    resource_inventory_service.list_resources(
        db,
        resource_type,
        current_user=make_user(
            role="Admin",
            hospital_id=hospital_id,
        ),
    )

    compiled = db.scalars.call_args.args[0].compile()

    assert hospital_id not in compiled.params.values()


@pytest.mark.parametrize("resource_type,_,__", RESOURCE_TYPES)
def test_unassigned_user_cannot_list_resources(
    resource_type, _, __
):
    db = MagicMock()

    with pytest.raises(AppException) as exc_info:
        resource_inventory_service.list_resources(
            db,
            resource_type,
            current_user=make_user(hospital_id=None),
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "HOSPITAL_ASSIGNMENT_REQUIRED"

    db.scalars.assert_not_called()


@pytest.mark.parametrize("resource_type,_,__", RESOURCE_TYPES)
def test_list_applies_search_category_and_status_filters(
    resource_type, _, __
):
    hospital_id = uuid4()

    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    resource_inventory_service.list_resources(
        db,
        resource_type,
        search="Gloves",
        category="Medical Supplies",
        status_filter="Available",
        current_user=make_user(hospital_id=hospital_id),
    )

    compiled = db.scalars.call_args.args[0].compile()
    sql = str(compiled)

    assert "hospital_id" in sql
    assert "name" in sql
    assert "category" in sql
    assert "status" in sql

    assert hospital_id in compiled.params.values()
    assert "Medical Supplies" in compiled.params.values()
    assert "Available" in compiled.params.values()


# ---------------------------------------------------------
# DETAIL AND HOSPITAL ISOLATION
# ---------------------------------------------------------


@pytest.mark.parametrize("resource_type,_,__", RESOURCE_TYPES)
def test_detail_is_scoped_to_users_hospital(
    resource_type, _, __
):
    hospital_id = uuid4()
    resource_id = uuid4()

    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        resource_inventory_service.get_resource(
            db,
            resource_type,
            resource_id,
            make_user(hospital_id=hospital_id),
        )

    assert exc_info.value.status_code == 404

    compiled = db.scalar.call_args.args[0].compile()

    assert "hospital_id" in str(compiled)
    assert hospital_id in compiled.params.values()


@pytest.mark.parametrize("resource_type,_,__", RESOURCE_TYPES)
def test_detail_returns_accessible_resource(
    resource_type, _, __
):
    hospital_id = uuid4()
    resource = make_resource(hospital_id)

    db = MagicMock()
    db.scalar.return_value = resource

    result = resource_inventory_service.get_resource(
        db,
        resource_type,
        resource.id,
        make_user(hospital_id=hospital_id),
    )

    assert result is resource


# ---------------------------------------------------------
# CREATION AND HOSPITAL ASSIGNMENT
# ---------------------------------------------------------


@pytest.mark.parametrize("resource_type,create_schema,_", RESOURCE_TYPES)
def test_creation_uses_authenticated_users_hospital(
    resource_type, create_schema, _
):
    hospital_id = uuid4()

    db = MagicMock()

    result = resource_inventory_service.create_resource(
        db,
        resource_type,
        make_resource_data(create_schema),
        make_user(
            role="HospitalAdmin",
            hospital_id=hospital_id,
        ),
    )

    created = db.add.call_args.args[0]

    assert result is created
    assert created.hospital_id == hospital_id
    assert created.name == "Surgical Gloves"
    assert created.quantity == 100

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(created)


@pytest.mark.parametrize("resource_type,create_schema,_", RESOURCE_TYPES)
def test_admin_creation_requires_explicit_hospital(
    resource_type, create_schema, _
):
    db = MagicMock()

    with pytest.raises(AppException) as exc_info:
        resource_inventory_service.create_resource(
            db,
            resource_type,
            make_resource_data(create_schema),
            make_user(role="Admin"),
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "HOSPITAL_SELECTION_REQUIRED"

    db.get.assert_not_called()
    db.add.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize("resource_type,create_schema,_", RESOURCE_TYPES)
def test_admin_creation_uses_selected_hospital(
    resource_type, create_schema, _
):
    hospital_id = uuid4()
    hospital = SimpleNamespace(id=hospital_id)

    db = MagicMock()
    db.get.return_value = hospital

    result = resource_inventory_service.create_resource(
        db,
        resource_type,
        make_resource_data(
            create_schema,
            hospital_id=hospital_id,
        ),
        make_user(role="Admin"),
    )

    created = db.add.call_args.args[0]

    assert result is created
    assert created.hospital_id == hospital_id

    db.get.assert_called_once()
    db.commit.assert_called_once()


@pytest.mark.parametrize("resource_type,create_schema,_", RESOURCE_TYPES)
def test_admin_creation_rejects_nonexistent_hospital(
    resource_type, create_schema, _
):
    hospital_id = uuid4()

    db = MagicMock()
    db.get.return_value = None

    with pytest.raises(AppException) as exc_info:
        resource_inventory_service.create_resource(
            db,
            resource_type,
            make_resource_data(
                create_schema,
                hospital_id=hospital_id,
            ),
            make_user(role="Admin"),
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "HOSPITAL_NOT_FOUND"

    db.add.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize("resource_type,create_schema,_", RESOURCE_TYPES)
def test_non_admin_cannot_create_for_another_hospital(
    resource_type, create_schema, _
):
    user_hospital_id = uuid4()
    requested_hospital_id = uuid4()

    db = MagicMock()

    with pytest.raises(AppException) as exc_info:
        resource_inventory_service.create_resource(
            db,
            resource_type,
            make_resource_data(
                create_schema,
                hospital_id=requested_hospital_id,
            ),
            make_user(
                role="HospitalAdmin",
                hospital_id=user_hospital_id,
            ),
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "HOSPITAL_ACCESS_DENIED"

    db.add.assert_not_called()
    db.commit.assert_not_called()


# ---------------------------------------------------------
# UPDATE
# ---------------------------------------------------------


@pytest.mark.parametrize("resource_type,_,update_schema", RESOURCE_TYPES)
def test_update_changes_resource_fields(
    resource_type, _, update_schema
):
    hospital_id = uuid4()
    resource = make_resource(hospital_id)

    db = MagicMock()
    db.scalar.return_value = resource

    result = resource_inventory_service.update_resource(
        db,
        resource_type,
        resource.id,
        update_schema(
            quantity=50,
            status="Low Stock",
        ),
        make_user(hospital_id=hospital_id),
    )

    assert result is resource
    assert resource.quantity == 50
    assert resource.status == "Low Stock"

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(resource)


@pytest.mark.parametrize("resource_type,_,update_schema", RESOURCE_TYPES)
def test_update_rejects_explicit_null_fields(
    resource_type, _, update_schema
):
    hospital_id = uuid4()
    resource = make_resource(hospital_id)

    db = MagicMock()
    db.scalar.return_value = resource

    with pytest.raises(AppException) as exc_info:
        resource_inventory_service.update_resource(
            db,
            resource_type,
            resource.id,
            update_schema(notes=None),
            make_user(hospital_id=hospital_id),
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "INVALID_UPDATE"

    db.commit.assert_not_called()


@pytest.mark.parametrize("resource_type,_,update_schema", RESOURCE_TYPES)
def test_cross_hospital_update_is_rejected(
    resource_type, _, update_schema
):
    resource = make_resource(uuid4())

    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        resource_inventory_service.update_resource(
            db,
            resource_type,
            resource.id,
            update_schema(quantity=50),
            make_user(hospital_id=uuid4()),
        )

    assert exc_info.value.status_code == 404
    db.commit.assert_not_called()


# ---------------------------------------------------------
# DELETE
# ---------------------------------------------------------


@pytest.mark.parametrize("resource_type,_,__", RESOURCE_TYPES)
def test_delete_removes_accessible_resource(
    resource_type, _, __
):
    hospital_id = uuid4()
    resource = make_resource(hospital_id)

    db = MagicMock()
    db.scalar.return_value = resource

    resource_inventory_service.delete_resource(
        db,
        resource_type,
        resource.id,
        make_user(hospital_id=hospital_id),
    )

    db.delete.assert_called_once_with(resource)
    db.commit.assert_called_once()


@pytest.mark.parametrize("resource_type,_,__", RESOURCE_TYPES)
def test_cross_hospital_delete_is_rejected(
    resource_type, _, __
):
    resource = make_resource(uuid4())

    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        resource_inventory_service.delete_resource(
            db,
            resource_type,
            resource.id,
            make_user(hospital_id=uuid4()),
        )

    assert exc_info.value.status_code == 404

    db.delete.assert_not_called()
    db.commit.assert_not_called()


# ---------------------------------------------------------
# INPUT VALIDATION
# ---------------------------------------------------------


@pytest.mark.parametrize(
    "schema",
    [SuppliesInventoryCreate, PharmacyStockCreate],
)
def test_creation_rejects_negative_quantity(schema):
    with pytest.raises(ValueError):
        schema(
            name="Surgical Gloves",
            category="Medical Supplies",
            quantity=-1,
            unit="Boxes",
            location="Central Store",
            status="Available",
        )


@pytest.mark.parametrize(
    "schema",
    [SuppliesInventoryUpdate, PharmacyStockUpdate],
)
def test_update_schema_rejects_negative_quantity(schema):
    with pytest.raises(ValueError):
        schema(quantity=-1)