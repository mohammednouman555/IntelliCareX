from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.patient import PatientCreate
from app.services import patient_service


def make_patient(hospital_id):
    return SimpleNamespace(
        id=uuid4(),
        hospital_id=hospital_id,
    )


def valid_patient_data():
    return PatientCreate(
        patient_code="PT-ISOLATION-001",
        full_name="Isolation Test Patient",
        date_of_birth="1995-05-15",
        gender="Other",
        phone=None,
        department="Cardiology",
        status="Registered",
    )


def test_admin_can_access_patient_from_any_hospital():
    hospital_a = uuid4()
    patient = make_patient(hospital_a)

    assert patient_service._can_access_patient(
        patient,
        "Admin",
        None,
    )


def test_user_can_access_patient_from_own_hospital():
    hospital_a = uuid4()
    patient = make_patient(hospital_a)

    assert patient_service._can_access_patient(
        patient,
        "Doctor",
        hospital_a,
    )


def test_user_cannot_access_patient_from_another_hospital():
    hospital_a = uuid4()
    hospital_b = uuid4()
    patient = make_patient(hospital_b)

    assert not patient_service._can_access_patient(
        patient,
        "Doctor",
        hospital_a,
    )


def test_user_without_hospital_cannot_access_patient():
    patient = make_patient(uuid4())

    assert not patient_service._can_access_patient(
        patient,
        "Nurse",
        None,
    )


def test_patient_listing_is_scoped_to_assigned_hospital():
    hospital_a = uuid4()
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    patient_service.list_patients(
        db=db,
        user_role="Doctor",
        user_hospital_id=hospital_a,
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile()

    assert "patients.hospital_id" in str(compiled)
    assert hospital_a in compiled.params.values()


def test_patient_listing_without_hospital_returns_no_records():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    result = patient_service.list_patients(
        db=db,
        user_role="Doctor",
        user_hospital_id=None,
    )

    statement = db.scalars.call_args.args[0]

    assert result == []
    assert "false" in str(statement.compile()).lower()


def test_create_patient_assigns_users_hospital():
    hospital_a = uuid4()
    db = MagicMock()
    db.scalar.return_value = None

    patient = patient_service.create_patient(
        db=db,
        data=valid_patient_data(),
        user_role="Receptionist",
        user_hospital_id=hospital_a,
    )

    assert patient.hospital_id == hospital_a
    db.add.assert_called_once_with(patient)
    db.commit.assert_called_once()


def test_admin_created_patient_is_unassigned_by_default():
    db = MagicMock()
    db.scalar.return_value = None

    patient = patient_service.create_patient(
        db=db,
        data=valid_patient_data(),
        user_role="Admin",
        user_hospital_id=None,
    )

    assert patient.hospital_id is None
    db.commit.assert_called_once()


def test_unassigned_user_cannot_create_patient():
    db = MagicMock()

    with pytest.raises(
        patient_service.PatientAccessError,
        match="assigned hospital",
    ):
        patient_service.create_patient(
            db=db,
            data=valid_patient_data(),
            user_role="Doctor",
            user_hospital_id=None,
        )

    db.add.assert_not_called()
    db.commit.assert_not_called()
