from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies.auth import get_current_user
from app.api.v1.endpoints.fhir import router
from app.db.session import get_db
from app.services import patient_service


def _client(db, user):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def test_fhir_patient_read_is_scoped_to_assigned_hospital():
    hospital_id = uuid4()
    db = MagicMock()
    db.scalar.return_value = None
    user = SimpleNamespace(role="Doctor", hospital_id=hospital_id)

    response = _client(db, user).get(f"/fhir/Patient/{uuid4()}")

    statement = db.scalar.call_args.args[0]
    compiled = statement.compile()
    assert response.status_code == 404
    assert "patients.hospital_id" in str(compiled)
    assert hospital_id in compiled.params.values()


def test_fhir_patient_search_is_scoped_to_assigned_hospital():
    hospital_id = uuid4()
    db = MagicMock()
    db.scalars.return_value.all.return_value = []
    user = SimpleNamespace(role="Doctor", hospital_id=hospital_id)

    response = _client(db, user).get("/fhir/Patient")

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile()
    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert "patients.hospital_id" in str(compiled)
    assert hospital_id in compiled.params.values()


def test_fhir_patient_creation_uses_authenticated_hospital(monkeypatch):
    hospital_id = uuid4()
    patient = SimpleNamespace(
        id=uuid4(),
        patient_code="FHIR-100",
        full_name="Taylor Example",
        status="Registered",
        gender="female",
        date_of_birth=date(1990, 1, 1),
        phone=None,
    )
    received = {}

    def create_patient(_db, _data, **kwargs):
        received.update(kwargs)
        return patient

    monkeypatch.setattr(patient_service, "create_patient", create_patient)
    user = SimpleNamespace(role="Doctor", hospital_id=hospital_id)

    response = _client(MagicMock(), user).post(
        "/fhir/Patient",
        json={
            "resourceType": "Patient",
            "identifier": [{"value": "FHIR-100"}],
            "name": [{"text": "Taylor Example"}],
            "birthDate": "1990-01-01",
            "gender": "female",
        },
    )

    assert response.status_code == 201
    assert received == {
        "user_role": "Doctor",
        "user_hospital_id": hospital_id,
    }


def test_fhir_non_admin_without_hospital_is_rejected():
    user = SimpleNamespace(role="Doctor", hospital_id=None)

    response = _client(MagicMock(), user).get("/fhir/Patient")

    assert response.status_code == 403
