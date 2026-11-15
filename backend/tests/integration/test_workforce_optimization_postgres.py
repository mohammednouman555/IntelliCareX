
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import engine
from app.db.models.hospital import Hospital
from app.db.models.department import Department
from app.db.models.patient import Patient
from app.db.models.staff import Staff
from app.db.models.bed import Bed
from app.db.models.appointment import Appointment
from app.db.models.admission import Admission

from app.services.workforce_service import optimize_workforce
from app.services.hospital_operations_service import load_hospital_baseline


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


def test_workforce_optimization_uses_real_postgres_records(
    db_session: Session,
):
    suffix = uuid4().hex[:12]

    # 1. Create a hospital and its department.
    hospital = Hospital(
        name=f"Workforce Test Hospital {suffix}",
        code=f"WFH-{suffix}",
        city="Hyderabad",
    )
    db_session.add(hospital)
    db_session.flush()

    department_name = f"Workforce Test Cardiology {suffix}"

    department = Department(
        name=department_name,
        code=f"WFD-{suffix}",
        description="PostgreSQL workforce integration test",
        capacity=20,
        hospital_id=hospital.id,
    )
    db_session.add(department)
    db_session.flush()

    # 2. Create active staff for all three configured roles.
    staff_records = []

    for role, count in (
        ("Doctor", 2),
        ("Nurse", 3),
        ("Support Staff", 2),
    ):
        for index in range(count):
            staff_records.append(
                Staff(
                    staff_code=f"WF-{suffix}-{role[:2]}-{index}",
                    full_name=f"Workforce {role} {index} {suffix}",
                    role=role,
                    department_id=department.id,
                    status="Active",
                )
            )

    db_session.add_all(staff_records)
    db_session.flush()

    doctor = next(
        staff for staff in staff_records
        if staff.role == "Doctor"
    )

    # 3. Create beds for the department.
    beds = [
        Bed(
            bed_code=f"WB-{suffix}-{index}",
            ward=f"Workforce Ward {suffix}",
            bed_type="General",
            status="Available",
            department_id=department.id,
        )
        for index in range(14)
    ]

    db_session.add_all(beds)
    db_session.flush()

    # 4. Create 14 patients, appointments and admissions.
    # All events are within both historical windows.
    today = date.today()
    first_event_day = today - timedelta(days=27)

    for index in range(14):
        event_day = first_event_day + timedelta(days=index)

        event_time = datetime.combine(
            event_day,
            time(hour=10),
            tzinfo=timezone.utc,
        )

        patient = Patient(
            patient_code=f"WFP-{suffix}-{index}",
            full_name=f"Workforce Test Patient {index} {suffix}",
            date_of_birth=date(1995, 5, 15),
            gender="Other",
            department=department_name,
            status="Registered",
            hospital_id=hospital.id,
            created_at=event_time,
        )

        db_session.add(patient)
        db_session.flush()

        appointment = Appointment(
            patient_id=patient.id,
            doctor_id=doctor.id,
            department_id=department.id,
            appointment_time=event_time,
            appointment_type="Consultation",
            status="Scheduled",
        )

        admission = Admission(
            patient_id=patient.id,
            bed_id=beds[index].id,
            admission_time=event_time,
            discharge_time=event_time + timedelta(hours=4),
            status="Discharged",
            reason="Workforce integration test",
        )

        db_session.add_all([appointment, admission])

    db_session.flush()

    # 5. Add records outside the 100-day historical window. These must not
    # contribute to forecasting or the hospital operational baseline.
    for index, event_day in enumerate((today - timedelta(days=101), today + timedelta(days=1))):
        event_time = datetime.combine(
            event_day,
            time(hour=10),
            tzinfo=timezone.utc,
        )
        boundary_patient = Patient(
            patient_code=f"WFP-BOUNDARY-{suffix}-{index}",
            full_name=f"Workforce Boundary Patient {index} {suffix}",
            date_of_birth=date(1995, 5, 15),
            gender="Other",
            department=department_name,
            status="Registered",
            hospital_id=hospital.id,
            created_at=event_time,
        )
        db_session.add(boundary_patient)
        db_session.flush()

        db_session.add_all([
            Appointment(
                patient_id=boundary_patient.id,
                doctor_id=doctor.id,
                department_id=department.id,
                appointment_time=event_time,
                appointment_type="Consultation",
                status="Scheduled",
            ),
            Admission(
                patient_id=boundary_patient.id,
                bed_id=beds[0].id,
                admission_time=event_time,
                discharge_time=event_time + timedelta(hours=4),
                status="Discharged",
                reason="Out-of-window workforce integration test",
            ),
        ])

    db_session.flush()

    # 6. Use a hospital-scoped user context.
    current_user = SimpleNamespace(
        role="HospitalAdmin",
        hospital_id=hospital.id,
    )

    # 7. Verify the real hospital-operations queries use the 100-day window
    # and exclude both the older and future boundary records.
    baseline = load_hospital_baseline(
        db=db_session,
        current_user=current_user,
    )
    assert baseline["historical_days"] == 100
    assert baseline["departments"][0]["historical_patients"] == 14
    assert baseline["departments"][0]["historical_appointments"] == 14
    assert baseline["departments"][0]["historical_admissions"] == 14

    # 8. Execute the real workforce service without mocks.
    result = optimize_workforce(
        db=db_session,
        current_user=current_user,
    )

    # 7. Verify the response contract.
    assert result["data_source"] == (
        "Hospital database records and department-level "
        "historical registration estimates"
    )


    assert set(result.keys()) == {
        "data_source",
        "summary",
        "allocations",
        "hospitals",
        "excluded_departments",
    }

    assert result["excluded_departments"] == []

    assert len(result["hospitals"]) == 1

    hospital_result = result["hospitals"][0]

    assert hospital_result["hospital_id"] == str(hospital.id)
    assert hospital_result["hospital_name"] == hospital.name
    assert hospital_result["summary"] == result["summary"]
    assert hospital_result["allocations"] == result["allocations"]


    summary = result["summary"]

    assert summary["total_required_staff"] == 3
    assert summary["total_allocated_staff"] == 3
    assert summary["total_shortage"] == 0
    assert summary["optimization_status"] == "Optimal"

    # 8. Verify all three role allocations.
    allocations = {
        item["role"]: item
        for item in result["allocations"]
    }

    assert set(allocations.keys()) == {
        "Doctor",
        "Nurse",
        "Support Staff",
    }

    expected_pools = {
        "Doctor": 2,
        "Nurse": 3,
        "Support Staff": 2,
    }

    for role, item in allocations.items():
        assert item["department"] == department_name

        assert item["forecast_demand"] == pytest.approx(
            (14 / 100) * 7,
            abs=0.01,
        )

        assert item["required_staff"] == 1
        assert item["available_pool"] == expected_pools[role]
        assert item["allocated_staff"] == 1
        assert item["shortage"] == 0
