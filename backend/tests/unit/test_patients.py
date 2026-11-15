import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.patient import PatientCreate, PatientUpdate


def valid_patient_data():
    return {
        "patient_code": "PT-TEST-001",
        "full_name": "Demo Patient",
        "date_of_birth": "1995-05-15",
        "gender": "Other",
        "phone": "",
        "department": "Cardiology",
        "status": "Registered",
    }


def test_valid_patient_input():
    patient = PatientCreate(**valid_patient_data())

    assert patient.patient_code == "PT-TEST-001"
    assert patient.full_name == "Demo Patient"
    assert patient.phone is None


def test_patient_code_cannot_be_empty():
    data = valid_patient_data()
    data["patient_code"] = "   "

    with pytest.raises(ValidationError):
        PatientCreate(**data)


def test_future_birth_date_is_rejected():
    data = valid_patient_data()
    data["date_of_birth"] = (
        date.today() + timedelta(days=1)
    ).isoformat()

    with pytest.raises(ValidationError):
        PatientCreate(**data)


def test_partial_update_is_supported():
    update = PatientUpdate(status="Discharged")

    assert update.model_dump(exclude_unset=True) == {
        "status": "Discharged"
    }


def test_unknown_update_fields_are_rejected():
    with pytest.raises(ValidationError):
        PatientUpdate(unknown_field="value")