from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.exceptions import AppException
from app.schemas.medical_equipment import (
    MedicalEquipmentCreate,
    MedicalEquipmentUpdate,
)
from app.services import medical_equipment_service


def make_user(role="Doctor", hospital_id=None):
    return SimpleNamespace(
        role=role,
        hospital_id=hospital_id,
    )


def make_equipment(hospital_id):
    return SimpleNamespace(
        id=uuid4(),
        hospital_id=hospital_id,
        name="Ventilator",
        category="Life Support",
        quantity=5,
        unit="Units",
        location="ICU",
        status="Available",
        notes=None,
    )


def make_equipment_data(hospital_id=None):
    return MedicalEquipmentCreate(
        name="Ventilator",
        category="Life Support",
        quantity=5,
        unit="Units",
        location="ICU",
        status="Available",
        hospital_id=hospital_id,
    )


# ---------------------------------------------------------
# LISTING AND HOSPITAL ISOLATION
# ---------------------------------------------------------


def test_list_returns_records_scoped_to_users_hospital():
    hospital_id = uuid4()
    rows = [make_equipment(hospital_id)]

    db = MagicMock()
    db.scalars.return_value.all.return_value = rows

    result = medical_equipment_service.list_medical_equipment(
        db,
        current_user=make_user(hospital_id=hospital_id),
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile()

    assert result == rows
    assert "medical_equipment.hospital_id" in str(compiled)
    assert hospital_id in compiled.params.values()


def test_admin_listing_is_not_restricted_to_one_hospital():
    hospital_id = uuid4()
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    medical_equipment_service.list_medical_equipment(
        db,
        current_user=make_user(
            role="Admin",
            hospital_id=hospital_id,
        ),
    )

    compiled = db.scalars.call_args.args[0].compile()

    assert hospital_id not in compiled.params.values()


def test_unassigned_hospital_user_cannot_list_equipment():
    db = MagicMock()

    with pytest.raises(AppException) as exc_info:
        medical_equipment_service.list_medical_equipment(
            db,
            current_user=make_user(hospital_id=None),
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "HOSPITAL_ASSIGNMENT_REQUIRED"
    db.scalars.assert_not_called()


def test_list_applies_search_category_and_status_filters():
    hospital_id = uuid4()
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    medical_equipment_service.list_medical_equipment(
        db,
        search="Ventilator",
        category="Life Support",
        status="Available",
        current_user=make_user(hospital_id=hospital_id),
    )

    compiled = db.scalars.call_args.args[0].compile()
    sql = str(compiled)

    assert "medical_equipment.hospital_id" in sql
    assert "medical_equipment.name" in sql
    assert "medical_equipment.category" in sql
    assert "medical_equipment.status" in sql

    assert hospital_id in compiled.params.values()
    assert "Life Support" in compiled.params.values()
    assert "Available" in compiled.params.values()


# ---------------------------------------------------------
# DETAIL AND HOSPITAL ISOLATION
# ---------------------------------------------------------


def test_detail_is_scoped_to_users_hospital():
    hospital_id = uuid4()
    equipment_id = uuid4()

    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        medical_equipment_service.get_medical_equipment(
            db,
            equipment_id,
            make_user(hospital_id=hospital_id),
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "MEDICAL_EQUIPMENT_NOT_FOUND"

    compiled = db.scalar.call_args.args[0].compile()

    assert "medical_equipment.hospital_id" in str(compiled)
    assert hospital_id in compiled.params.values()


def test_detail_returns_equipment_when_accessible():
    hospital_id = uuid4()
    equipment = make_equipment(hospital_id)

    db = MagicMock()
    db.scalar.return_value = equipment

    result = medical_equipment_service.get_medical_equipment(
        db,
        equipment.id,
        make_user(hospital_id=hospital_id),
    )

    assert result is equipment


# ---------------------------------------------------------
# CREATION AND HOSPITAL ASSIGNMENT
# ---------------------------------------------------------


def test_creation_uses_authenticated_users_hospital():
    hospital_id = uuid4()

    db = MagicMock()
    db.get.return_value = object()

    result = medical_equipment_service.create_medical_equipment(
        db,
        make_equipment_data(),
        make_user(
            role="HospitalAdmin",
            hospital_id=hospital_id,
        ),
    )

    created = db.add.call_args.args[0]

    assert result is created
    assert created.hospital_id == hospital_id
    assert created.name == "Ventilator"
    assert created.quantity == 5

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(created)


def test_creation_rejects_different_requested_hospital():
    user_hospital_id = uuid4()
    requested_hospital_id = uuid4()

    db = MagicMock()

    with pytest.raises(AppException) as exc_info:
        medical_equipment_service.create_medical_equipment(
            db,
            make_equipment_data(
                hospital_id=requested_hospital_id
            ),
            make_user(
                role="HospitalAdmin",
                hospital_id=user_hospital_id,
            ),
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "HOSPITAL_NOT_FOUND"

    db.get.assert_not_called()
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_admin_creation_requires_explicit_hospital():
    db = MagicMock()

    with pytest.raises(AppException) as exc_info:
        medical_equipment_service.create_medical_equipment(
            db,
            make_equipment_data(),
            make_user(role="Admin"),
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "HOSPITAL_REQUIRED"

    db.get.assert_not_called()
    db.add.assert_not_called()


def test_admin_creation_uses_selected_hospital():
    hospital_id = uuid4()

    db = MagicMock()
    db.get.return_value = object()

    result = medical_equipment_service.create_medical_equipment(
        db,
        make_equipment_data(hospital_id=hospital_id),
        make_user(role="Admin"),
    )

    created = db.add.call_args.args[0]

    assert result is created
    assert created.hospital_id == hospital_id
    db.get.assert_called_once()
    db.commit.assert_called_once()


def test_creation_rejects_nonexistent_hospital():
    hospital_id = uuid4()

    db = MagicMock()
    db.get.return_value = None

    with pytest.raises(AppException) as exc_info:
        medical_equipment_service.create_medical_equipment(
            db,
            make_equipment_data(hospital_id=hospital_id),
            make_user(role="Admin"),
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.code == "HOSPITAL_NOT_FOUND"

    db.add.assert_not_called()
    db.commit.assert_not_called()


# ---------------------------------------------------------
# UPDATE AND DELETE
# ---------------------------------------------------------


def test_update_changes_equipment_fields():
    hospital_id = uuid4()
    equipment = make_equipment(hospital_id)

    db = MagicMock()
    db.scalar.return_value = equipment

    result = medical_equipment_service.update_medical_equipment(
        db,
        equipment.id,
        MedicalEquipmentUpdate(
            quantity=10,
            status="In Use",
        ),
        make_user(hospital_id=hospital_id),
    )

    assert result is equipment
    assert equipment.quantity == 10
    assert equipment.status == "In Use"

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(equipment)


def test_update_rejects_explicit_null_fields():
    hospital_id = uuid4()
    equipment = make_equipment(hospital_id)

    db = MagicMock()
    db.scalar.return_value = equipment

    with pytest.raises(AppException) as exc_info:
        medical_equipment_service.update_medical_equipment(
            db,
            equipment.id,
            MedicalEquipmentUpdate(notes=None),
            make_user(hospital_id=hospital_id),
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "INVALID_UPDATE"

    db.commit.assert_not_called()


def test_cross_hospital_update_is_rejected():
    user_hospital_id = uuid4()
    equipment = make_equipment(uuid4())

    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        medical_equipment_service.update_medical_equipment(
            db,
            equipment.id,
            MedicalEquipmentUpdate(quantity=10),
            make_user(hospital_id=user_hospital_id),
        )

    assert exc_info.value.status_code == 404
    db.commit.assert_not_called()


def test_delete_removes_accessible_equipment():
    hospital_id = uuid4()
    equipment = make_equipment(hospital_id)

    db = MagicMock()
    db.scalar.return_value = equipment

    medical_equipment_service.delete_medical_equipment(
        db,
        equipment.id,
        make_user(hospital_id=hospital_id),
    )

    db.delete.assert_called_once_with(equipment)
    db.commit.assert_called_once()


def test_cross_hospital_delete_is_rejected():
    equipment = make_equipment(uuid4())

    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(AppException) as exc_info:
        medical_equipment_service.delete_medical_equipment(
            db,
            equipment.id,
            make_user(hospital_id=uuid4()),
        )

    assert exc_info.value.status_code == 404
    db.delete.assert_not_called()
    db.commit.assert_not_called()