from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.hospital import Hospital
from app.db.models.patient import Patient
from app.db.session import engine
from app.services.patient_service import (
    create_patient,
    get_patient,
    list_patients,
    update_patient,
    delete_patient,
    PatientAccessError,
    InvalidHospitalAssignmentError,
)
from app.schemas.patient import PatientCreate, PatientUpdate


@pytest.fixture
def db_session():
    """Use a rollback-only transaction against the test database."""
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

        yield db
    finally:
        db.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


def create_hospital(db: Session, label: str) -> Hospital:
    suffix = uuid4().hex

    hospital = Hospital(
        name=f"Isolation Test Hospital {label} {suffix}",
        code=f"ISO-{label}-{suffix}",
        city="Hyderabad",
    )

    db.add(hospital)
    db.flush()
    return hospital


def create_patient_record(
    db: Session,
    hospital_id,
    code: str | None = None,
) -> Patient:
    suffix = uuid4().hex

    patient = Patient(
        patient_code=code or f"PT-{uuid4().hex[:12]}",
        full_name=f"Isolation Patient {suffix}",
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


def test_postgres_patient_list_is_scoped_to_hospital(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")
    hospital_b = create_hospital(db_session, "B")

    patient_a = create_patient_record(db_session, hospital_a.id)
    create_patient_record(db_session, hospital_b.id)

    patients = list_patients(
        db=db_session,
        user_role="Doctor",
        user_hospital_id=hospital_a.id,
    )

    assert [patient.id for patient in patients] == [patient_a.id]


def test_postgres_patient_from_another_hospital_is_not_found(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")
    hospital_b = create_hospital(db_session, "B")

    patient_b = create_patient_record(db_session, hospital_b.id)

    result = get_patient(
        db=db_session,
        patient_id=patient_b.id,
        user_role="Nurse",
        user_hospital_id=hospital_a.id,
    )

    assert result is None


def test_postgres_admin_can_read_patient_across_hospitals(
    db_session: Session,
):
    hospital_b = create_hospital(db_session, "B")
    patient_b = create_patient_record(db_session, hospital_b.id)

    result = get_patient(
        db=db_session,
        patient_id=patient_b.id,
        user_role="Admin",
        user_hospital_id=None,
    )

    assert result is not None
    assert result.id == patient_b.id


def test_postgres_unassigned_user_sees_no_patients(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")
    create_patient_record(db_session, hospital_a.id)

    patients = list_patients(
        db=db_session,
        user_role="Receptionist",
        user_hospital_id=None,
    )

    assert patients == []


def test_postgres_patient_creation_assigns_hospital(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")

    data = PatientCreate(
        patient_code=f"PT-{uuid4().hex[:12]}",
        full_name="New Isolation Patient",
        date_of_birth="1995-05-15",
        gender="Other",
        phone=None,
        department="Cardiology",
        status="Registered",
    )

    patient = create_patient(
        db=db_session,
        data=data,
        user_role="Receptionist",
        user_hospital_id=hospital_a.id,
    )

    assert patient.hospital_id == hospital_a.id


def test_postgres_unassigned_user_cannot_create_patient(
    db_session: Session,
):
    data = PatientCreate(
        patient_code=f"PT-{uuid4().hex[:12]}",
        full_name="Unassigned Patient",
        date_of_birth="1995-05-15",
        gender="Other",
        phone=None,
        department="Cardiology",
        status="Registered",
    )

    with pytest.raises(PatientAccessError):
        create_patient(
            db=db_session,
            data=data,
            user_role="Doctor",
            user_hospital_id=None,
        )


def test_postgres_user_cannot_update_patient_from_another_hospital(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")
    hospital_b = create_hospital(db_session, "B")
    patient_b = create_patient_record(db_session, hospital_b.id)

    data = PatientUpdate(full_name="Unauthorized Change")

    with pytest.raises(PatientAccessError):
        update_patient(
            db=db_session,
            patient=patient_b,
            data=data,
            user_role="Doctor",
            user_hospital_id=hospital_a.id,
        )

    assert patient_b.full_name != "Unauthorized Change"


def test_postgres_user_cannot_delete_patient_from_another_hospital(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")
    hospital_b = create_hospital(db_session, "B")
    patient_b = create_patient_record(db_session, hospital_b.id)
    patient_id = patient_b.id

    with pytest.raises(PatientAccessError):
        delete_patient(
            db=db_session,
            patient=patient_b,
            user_role="Nurse",
            user_hospital_id=hospital_a.id,
        )

    # The record must still exist in the database.
    assert db_session.scalar(
        select(Patient).where(Patient.id == patient_id)
    ) is not None


def test_postgres_user_can_update_patient_in_own_hospital(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")
    patient_a = create_patient_record(db_session, hospital_a.id)

    data = PatientUpdate(full_name="Authorized Change")

    updated = update_patient(
        db=db_session,
        patient=patient_a,
        data=data,
        user_role="Doctor",
        user_hospital_id=hospital_a.id,
    )

    assert updated.full_name == "Authorized Change"
    assert updated.hospital_id == hospital_a.id



def test_postgres_user_can_delete_patient_in_own_hospital(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")
    patient_a = create_patient_record(db_session, hospital_a.id)
    patient_id = patient_a.id

    delete_patient(
        db=db_session,
        patient=patient_a,
        user_role="HospitalAdmin",
        user_hospital_id=hospital_a.id,
    )

    assert db_session.scalar(
        select(Patient).where(Patient.id == patient_id)
    ) is None


def test_postgres_admin_can_assign_patient_to_hospital(
    db_session: Session,
):
    hospital = create_hospital(db_session, "ADMIN")

    data = PatientCreate(
        patient_code=f"PT-{uuid4().hex[:12]}",
        full_name="Admin Assigned Patient",
        date_of_birth="1995-05-15",
        gender="Other",
        department="Cardiology",
        hospital_id=hospital.id,
    )

    patient = create_patient(
        db=db_session,
        data=data,
        user_role="Admin",
        user_hospital_id=None,
    )

    assert patient.hospital_id == hospital.id


def test_postgres_admin_cannot_assign_patient_to_missing_hospital(
    db_session: Session,
):
    missing_hospital_id = uuid4()

    data = PatientCreate(
        patient_code=f"PT-{uuid4().hex[:12]}",
        full_name="Invalid Hospital Patient",
        date_of_birth="1995-05-15",
        gender="Other",
        department="Cardiology",
        hospital_id=missing_hospital_id,
    )

    with pytest.raises(InvalidHospitalAssignmentError):
        create_patient(
            db=db_session,
            data=data,
            user_role="Admin",
            user_hospital_id=None,
        )


def test_postgres_non_admin_cannot_override_hospital_assignment(
    db_session: Session,
):
    hospital_a = create_hospital(db_session, "A")
    hospital_b = create_hospital(db_session, "B")

    data = PatientCreate(
        patient_code=f"PT-{uuid4().hex[:12]}",
        full_name="Hospital Scoped Patient",
        date_of_birth="1995-05-15",
        gender="Other",
        department="Cardiology",
        hospital_id=hospital_b.id,
    )

    patient = create_patient(
        db=db_session,
        data=data,
        user_role="Doctor",
        user_hospital_id=hospital_a.id,
    )

    assert patient.hospital_id == hospital_a.id
    assert patient.hospital_id != hospital_b.id


def test_postgres_admin_can_create_unassigned_patient(
    db_session: Session,
):
    data = PatientCreate(
        patient_code=f"PT-{uuid4().hex[:12]}",
        full_name="Unassigned Admin Patient",
        date_of_birth="1995-05-15",
        gender="Other",
        department="Cardiology",
    )

    patient = create_patient(
        db=db_session,
        data=data,
        user_role="Admin",
        user_hospital_id=None,
    )

    assert patient.hospital_id is None
