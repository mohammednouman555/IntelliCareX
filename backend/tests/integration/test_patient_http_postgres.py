from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.models.hospital import Hospital
from app.db.models.patient import Patient
from app.db.models.user import User
from app.db.session import engine, get_db
from app.main import app


client = TestClient(app)


@pytest.fixture
def patient_http_db():
    connection = engine.connect()
    outer_transaction = connection.begin()
    db = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        database_name = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if database_name != "intellicarex_test":
            pytest.fail(
                "Safety check failed: expected intellicarex_test, "
                f"connected to {database_name!r}."
            )

        def override_get_db():
            yield db

        app.dependency_overrides[get_db] = override_get_db
        yield db

    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


def create_hospital(db: Session, label: str) -> Hospital:
    suffix = uuid4().hex[:12]
    hospital = Hospital(
        name=f"HTTP Test Hospital {label} {suffix}",
        code=f"HTTP-{label}-{suffix}",
        city="Hyderabad",
    )
    db.add(hospital)
    db.flush()
    return hospital


def create_user(
    db: Session,
    hospital_id,
    role: str = "Doctor",
) -> User:
    suffix = uuid4().hex[:12]
    user = User(
        id=uuid4(),
        username=f"http_user_{suffix}",
        email=f"{suffix}@example.test",
        full_name="HTTP Patient Test User",
        password_hash="not-used-in-this-test",
        role=role,
        hospital_id=hospital_id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def create_patient(db: Session, hospital_id) -> Patient:
    suffix = uuid4().hex[:12]
    patient = Patient(
        patient_code=f"PH-{suffix}",
        full_name="HTTP Isolation Patient",
        date_of_birth=date(1995, 5, 15),
        gender="Other",
        phone=None,
        department="Cardiology",
        status="Registered",
        hospital_id=hospital_id,
    )
    db.add(patient)
    db.flush()
    return patient


def auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(
        subject=str(user.id),
        role=user.role,
    )
    return {"Authorization": f"Bearer {token}"}


def test_patient_list_without_token_returns_401(
    patient_http_db: Session,
):
    response = client.get("/api/v1/patients/")
    assert response.status_code == 401


def test_doctor_can_read_patient_in_own_hospital(
    patient_http_db: Session,
):
    hospital = create_hospital(patient_http_db, "A")
    doctor = create_user(patient_http_db, hospital.id)
    patient = create_patient(patient_http_db, hospital.id)

    response = client.get(
        f"/api/v1/patients/{patient.id}",
        headers=auth_headers(doctor),
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(patient.id)


def test_doctor_cannot_read_patient_from_another_hospital(
    patient_http_db: Session,
):
    hospital_a = create_hospital(patient_http_db, "A")
    hospital_b = create_hospital(patient_http_db, "B")
    doctor = create_user(patient_http_db, hospital_a.id)
    patient_b = create_patient(patient_http_db, hospital_b.id)

    response = client.get(
        f"/api/v1/patients/{patient_b.id}",
        headers=auth_headers(doctor),
    )

    assert response.status_code == 404


def test_doctor_cannot_delete_patient(
    patient_http_db: Session,
):
    hospital = create_hospital(patient_http_db, "A")
    doctor = create_user(patient_http_db, hospital.id)
    patient = create_patient(patient_http_db, hospital.id)

    response = client.delete(
        f"/api/v1/patients/{patient.id}",
        headers=auth_headers(doctor),
    )

    assert response.status_code == 403


def test_doctor_cannot_update_patient_from_another_hospital(
    patient_http_db: Session,
):
    hospital_a = create_hospital(patient_http_db, "A")
    hospital_b = create_hospital(patient_http_db, "B")
    doctor = create_user(patient_http_db, hospital_a.id)
    patient_b = create_patient(patient_http_db, hospital_b.id)

    response = client.patch(
        f"/api/v1/patients/{patient_b.id}",
        headers=auth_headers(doctor),
        json={"full_name": "Unauthorized Change"},
    )

    assert response.status_code == 404


def test_admin_can_assign_patient_to_hospital(
    patient_http_db: Session,
):
    hospital = create_hospital(patient_http_db, "ADMIN")
    admin = create_user(
        patient_http_db,
        hospital_id=None,
        role="Admin",
    )

    response = client.post(
        "/api/v1/patients/",
        headers=auth_headers(admin),
        json={
            "patient_code": f"PA-{uuid4().hex[:12]}",
            "full_name": "Admin Assigned Patient",
            "date_of_birth": "1995-05-15",
            "gender": "Other",
            "department": "Cardiology",
            "hospital_id": str(hospital.id),
        },
    )

    assert response.status_code == 201
    assert response.json()["hospital_id"] == str(hospital.id)


def test_admin_cannot_assign_patient_to_missing_hospital(
    patient_http_db: Session,
):
    admin = create_user(
        patient_http_db,
        hospital_id=None,
        role="Admin",
    )

    response = client.post(
        "/api/v1/patients/",
        headers=auth_headers(admin),
        json={
            "patient_code": f"PA-{uuid4().hex[:12]}",
            "full_name": "Invalid Hospital Patient",
            "date_of_birth": "1995-05-15",
            "gender": "Other",
            "department": "Cardiology",
            "hospital_id": str(uuid4()),
        },
    )

    assert response.status_code == 404


def test_doctor_cannot_override_hospital_assignment(
    patient_http_db: Session,
):
    hospital_a = create_hospital(patient_http_db, "A")
    hospital_b = create_hospital(patient_http_db, "B")
    doctor = create_user(patient_http_db, hospital_a.id)

    response = client.post(
        "/api/v1/patients/",
        headers=auth_headers(doctor),
        json={
            "patient_code": f"PA-{uuid4().hex[:12]}",
            "full_name": "Doctor Created Patient",
            "date_of_birth": "1995-05-15",
            "gender": "Other",
            "department": "Cardiology",
            "hospital_id": str(hospital_b.id),
        },
    )

    assert response.status_code == 201
    assert response.json()["hospital_id"] == str(hospital_a.id)
    assert response.json()["hospital_id"] != str(hospital_b.id)


def test_admin_can_create_unassigned_patient(
    patient_http_db: Session,
):
    admin = create_user(
        patient_http_db,
        hospital_id=None,
        role="Admin",
    )

    response = client.post(
        "/api/v1/patients/",
        headers=auth_headers(admin),
        json={
            "patient_code": f"PA-{uuid4().hex[:12]}",
            "full_name": "Unassigned Admin Patient",
            "date_of_birth": "1995-05-15",
            "gender": "Other",
            "department": "Cardiology",
        },
    )

    assert response.status_code == 201
    assert response.json()["hospital_id"] is None


def test_hospital_list_without_token_returns_401(patient_http_db: Session):
    response = client.get('/api/v1/hospitals/')
    assert response.status_code == 401



def test_authenticated_user_can_list_only_assigned_hospital(
    patient_http_db: Session,
):
    assigned_hospital = create_hospital(patient_http_db, "LIST")
    another_hospital = create_hospital(patient_http_db, "OTHER")

    doctor = create_user(patient_http_db, assigned_hospital.id)

    response = client.get(
        "/api/v1/hospitals/",
        headers=auth_headers(doctor),
    )

    assert response.status_code == 200

    hospitals = response.json()

    assert len(hospitals) == 1
    assert hospitals[0]["id"] == str(assigned_hospital.id)
    assert hospitals[0]["id"] != str(another_hospital.id)

    assert all(
        {"id", "name", "code", "city", "created_at"} <= item.keys()
        for item in hospitals
    )



def test_admin_can_list_all_hospitals(patient_http_db: Session):
    hospital_one = create_hospital(patient_http_db, "ADMIN1")
    hospital_two = create_hospital(patient_http_db, "ADMIN2")

    admin = create_user(
        patient_http_db,
        hospital_id=None,
        role="Admin",
    )

    response = client.get(
        "/api/v1/hospitals/",
        headers=auth_headers(admin),
    )

    assert response.status_code == 200

    hospital_ids = {item["id"] for item in response.json()}

    assert {
        str(hospital_one.id),
        str(hospital_two.id),
    }.issubset(hospital_ids)


def test_unassigned_doctor_cannot_list_hospitals(
    patient_http_db: Session,
):
    doctor = create_user(
        patient_http_db,
        hospital_id=None,
        role="Doctor",
    )

    response = client.get(
        "/api/v1/hospitals/",
        headers=auth_headers(doctor),
    )

    assert response.status_code == 403