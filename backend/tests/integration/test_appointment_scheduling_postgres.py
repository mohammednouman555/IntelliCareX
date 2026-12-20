
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from threading import Barrier, Lock
from uuid import uuid4

import pytest
from sqlalchemy import delete, text

from app.core.config import settings
from app.core.exceptions import AppException
from app.db.models.appointment import Appointment
from app.db.models.department import Department
from app.db.models.hospital import Hospital
from app.db.models.patient import Patient
from app.db.models.staff import Staff
from app.db.session import SessionLocal
from app.schemas.appointment import AppointmentCreate, AppointmentUpdate
from app.services.appointment_service import (
    create_appointment,
    update_appointment,
)


pytestmark = pytest.mark.skipif(
    os.getenv("INTELLICAREX_RUN_APPOINTMENT_CONCURRENCY_TESTS") != "1",
    reason=(
        "Requires explicit approval for committed PostgreSQL "
        "test-only records."
    ),
)


def _assert_test_database(db):
    configured_database = settings.database_url.database

    actual_database = db.execute(
        text("SELECT current_database()")
    ).scalar_one()

    if configured_database != "intellicarex_test":
        raise RuntimeError(
            "Appointment concurrency tests require the configured "
            "database to be exactly 'intellicarex_test'."
        )

    if actual_database != "intellicarex_test":
        raise RuntimeError(
            "Appointment concurrency tests connected to an unexpected "
            f"database: {actual_database!r}."
        )


@pytest.fixture
def appointment_environment():
    """
    Create committed, uniquely identifiable records for independent
    PostgreSQL sessions.

    Cleanup deletes only records belonging to this test environment.
    """
    db = SessionLocal()
    safe_database = False
    environment = None

    try:
        _assert_test_database(db)
        safe_database = True

        suffix = uuid4().hex[:20]

        hospital = Hospital(
            name=f"Appointment Test Hospital {suffix}",
            code=f"APT-H-{suffix}",
            city="Hyderabad",
        )

        db.add(hospital)
        db.flush()

        department = Department(
            name=f"Appointment Test Department {suffix}",
            code=f"APT-D-{suffix}",
            capacity=30,
            hospital_id=hospital.id,
        )

        db.add(department)
        db.flush()

        doctor_one = Staff(
            staff_code=f"APT-S1-{suffix}",
            full_name="Appointment Test Doctor One",
            role="Doctor",
            specialization="General Medicine",
            department_id=department.id,
            status="Active",
        )

        doctor_two = Staff(
            staff_code=f"APT-S2-{suffix}",
            full_name="Appointment Test Doctor Two",
            role="Doctor",
            specialization="General Medicine",
            department_id=department.id,
            status="Active",
        )

        db.add_all([doctor_one, doctor_two])
        db.flush()

        patient_one = Patient(
            patient_code=f"APT-P1-{suffix}",
            full_name="Appointment Test Patient One",
            date_of_birth=date(1990, 1, 1),
            gender="Male",
            phone=f"91{suffix[:10]}",
            department="General Medicine",
            status="Active",
            hospital_id=hospital.id,
        )

        patient_two = Patient(
            patient_code=f"APT-P2-{suffix}",
            full_name="Appointment Test Patient Two",
            date_of_birth=date(1992, 1, 1),
            gender="Male",
            phone=f"92{suffix[:10]}",
            department="General Medicine",
            status="Active",
            hospital_id=hospital.id,
        )

        db.add_all([patient_one, patient_two])
        db.commit()

        environment = {
            "hospital_id": hospital.id,
            "department_id": department.id,
            "doctor_one_id": doctor_one.id,
            "doctor_two_id": doctor_two.id,
            "patient_one_id": patient_one.id,
            "patient_two_id": patient_two.id,
            "user": type(
                "TestAdmin",
                (),
                {
                    "id": uuid4(),
                    "role": "Admin",
                    "hospital_id": None,
                },
            )(),
            "appointment_time": (
                datetime.now(timezone.utc)
                + timedelta(days=7)
            ).replace(second=0, microsecond=0),
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

    try:
        yield environment

    finally:
        if safe_database and environment is not None:
            cleanup_db = SessionLocal()

            try:
                _assert_test_database(cleanup_db)

                patient_ids = [
                    environment["patient_one_id"],
                    environment["patient_two_id"],
                ]

                doctor_ids = [
                    environment["doctor_one_id"],
                    environment["doctor_two_id"],
                ]

                cleanup_db.execute(
                    delete(Appointment).where(
                        (Appointment.patient_id.in_(patient_ids))
                        | (Appointment.doctor_id.in_(doctor_ids))
                    )
                )

                cleanup_db.execute(
                    delete(Patient).where(
                        Patient.id.in_(patient_ids)
                    )
                )

                cleanup_db.execute(
                    delete(Staff).where(
                        Staff.id.in_(doctor_ids)
                    )
                )

                cleanup_db.execute(
                    delete(Department).where(
                        Department.id == environment["department_id"]
                    )
                )

                cleanup_db.execute(
                    delete(Hospital).where(
                        Hospital.id == environment["hospital_id"]
                    )
                )

                cleanup_db.commit()

            except Exception:
                cleanup_db.rollback()
                raise

            finally:
                cleanup_db.close()


def _appointment_data(
    environment,
    patient_id,
    doctor_id,
    appointment_time,
    duration_minutes=30,
):
    return AppointmentCreate(
        patient_id=patient_id,
        doctor_id=doctor_id,
        department_id=environment["department_id"],
        appointment_time=appointment_time,
        duration_minutes=duration_minutes,
    )


def _run_concurrently(operations):
    """
    Execute operations using independent PostgreSQL sessions.

    All workers synchronize immediately before calling the service.
    Each operation returns either success, HTTP 409 conflict, or error.
    """
    barrier = Barrier(len(operations))
    results = []
    results_lock = Lock()

    def worker(operation):
        db = SessionLocal()

        try:
            # Prevent an unexpected lock wait from hanging the test.
            db.execute(text("SET LOCAL lock_timeout = '10s'"))

            barrier.wait(timeout=15)

            operation(db)

            result = ("success", None)

        except AppException as exc:
            status_code = getattr(exc, "status_code", None)

            if status_code == 409:
                result = ("conflict", str(exc))
            else:
                result = ("error", repr(exc))

        except Exception as exc:
            result = ("error", repr(exc))

        finally:
            db.close()

        with results_lock:
            results.append(result)

    with ThreadPoolExecutor(max_workers=len(operations)) as executor:
        futures = [
            executor.submit(worker, operation)
            for operation in operations
        ]

        for future in futures:
            future.result(timeout=25)

    return results


def _assert_one_success_one_conflict(results):
    assert len(results) == 2, results

    statuses = [status for status, _ in results]

    assert statuses.count("success") == 1, results
    assert statuses.count("conflict") == 1, results
    assert statuses.count("error") == 0, results


def test_concurrent_bookings_for_same_doctor_allow_only_one(
    appointment_environment,
):
    """
    Two patients attempt to book the same doctor at overlapping times.

    Exactly one booking must succeed.
    """
    env = appointment_environment
    appointment_time = env["appointment_time"]

    operations = [
        lambda db: create_appointment(
            db,
            _appointment_data(
                env,
                env["patient_one_id"],
                env["doctor_one_id"],
                appointment_time,
            ),
            env["user"],
        ),
        lambda db: create_appointment(
            db,
            _appointment_data(
                env,
                env["patient_two_id"],
                env["doctor_one_id"],
                appointment_time,
            ),
            env["user"],
        ),
    ]

    results = _run_concurrently(operations)

    _assert_one_success_one_conflict(results)


def test_concurrent_bookings_for_same_patient_allow_only_one(
    appointment_environment,
):
    """
    One patient attempts to book two different doctors simultaneously.

    Exactly one booking must succeed.
    """
    env = appointment_environment
    appointment_time = env["appointment_time"]

    operations = [
        lambda db: create_appointment(
            db,
            _appointment_data(
                env,
                env["patient_one_id"],
                env["doctor_one_id"],
                appointment_time,
            ),
            env["user"],
        ),
        lambda db: create_appointment(
            db,
            _appointment_data(
                env,
                env["patient_one_id"],
                env["doctor_two_id"],
                appointment_time,
            ),
            env["user"],
        ),
    ]

    results = _run_concurrently(operations)

    _assert_one_success_one_conflict(results)


def test_concurrent_reschedule_and_booking_allow_only_one(
    appointment_environment,
):
    """
    An existing appointment is rescheduled to a patient/doctor resource
    while another request attempts to book those same resources.

    Exactly one operation must succeed.
    """
    env = appointment_environment
    appointment_time = env["appointment_time"]

    original_time = appointment_time - timedelta(days=1)

    # Create the existing appointment before starting concurrent work.
    setup_db = SessionLocal()

    try:
        existing_appointment = create_appointment(
            setup_db,
            _appointment_data(
                env,
                env["patient_one_id"],
                env["doctor_one_id"],
                original_time,
            ),
            env["user"],
        )

        existing_appointment_id = existing_appointment.id

    finally:
        setup_db.close()

    def reschedule(db):
        return update_appointment(
            db,
            existing_appointment_id,
            AppointmentUpdate(
                patient_id=env["patient_two_id"],
                doctor_id=env["doctor_two_id"],
                department_id=env["department_id"],
                appointment_time=appointment_time,
            ),
            env["user"],
        )

    def create_competing_booking(db):
        return create_appointment(
            db,
            _appointment_data(
                env,
                env["patient_two_id"],
                env["doctor_two_id"],
                appointment_time,
            ),
            env["user"],
        )

    results = _run_concurrently(
        [
            reschedule,
            create_competing_booking,
        ]
    )

    _assert_one_success_one_conflict(results)


def test_back_to_back_appointments_are_allowed(
    appointment_environment,
):
    """
    Half-open interval policy:

    Appointment A: 10:00 - 10:30
    Appointment B: 10:30 - 11:00

    The appointments do not overlap, so both must succeed.
    """
    env = appointment_environment

    first_start = env["appointment_time"].replace(
        hour=10,
        minute=0,
    )

    second_start = first_start + timedelta(minutes=30)

    db = SessionLocal()

    try:
        first_appointment = create_appointment(
            db,
            _appointment_data(
                env,
                env["patient_one_id"],
                env["doctor_one_id"],
                first_start,
                duration_minutes=30,
            ),
            env["user"],
        )

        second_appointment = create_appointment(
            db,
            _appointment_data(
                env,
                env["patient_one_id"],
                env["doctor_one_id"],
                second_start,
                duration_minutes=30,
            ),
            env["user"],
        )

        assert first_appointment.id != second_appointment.id

        assert first_appointment.appointment_time == first_start
        assert second_appointment.appointment_time == second_start

    finally:
        db.close()
