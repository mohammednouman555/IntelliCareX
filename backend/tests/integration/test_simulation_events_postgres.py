
from datetime import timedelta, timezone, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.hospital import Hospital
from app.db.models.simulation import SimulationEventRecord
from app.db.session import engine
from app.schemas.simulation import (
    SimulationConfigurationCreate,
    SimulationStatus,
)
from app.services.simulation_service import SimulationService
from app.services.simulation_scheduler import (
    SimulationScheduler,
    SimulationSchedulerError,
)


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


def create_running_simulation(db: Session):
    suffix = uuid4().hex

    hospital = Hospital(
        name=f"Event Test Hospital {suffix}",
        code=f"EVT-{suffix}",
        city="Hyderabad",
    )
    db.add(hospital)
    db.flush()

    service = SimulationService(db)

    configuration = service.create_configuration(
        SimulationConfigurationCreate(
            hospital_id=str(hospital.id),
            name=f"Event Test Configuration {suffix}",
            speed_multiplier=1.0,
            duration_minutes=60,
            settings={},
        )
    )

    run = service.create_run(
        configuration_id=configuration.id,
        hospital_id=hospital.id,
    )

    run = service.start(run.id, hospital.id)

    return hospital, run


def test_postgres_event_scheduling_and_idempotency(
    db_session: Session,
):
    hospital, run = create_running_simulation(db_session)

    scheduler = SimulationScheduler(db_session)

    event_key = f"patient-arrival-{uuid4().hex}"
    payload = {
        "patient_code": f"SIM-{uuid4().hex[:12]}",
        "department": "Cardiology",
    }

    # 1. Schedule an event at the current simulated time.
    first_event = scheduler.schedule_at(
        run_id=run.id,
        event_type="patient_arrival",
        idempotency_key=event_key,
        scheduled_at=run.simulated_time,
        payload=payload,
    )

    assert first_event.id is not None
    assert first_event.run_id == run.id
    assert first_event.hospital_id == hospital.id
    assert first_event.event_type == "patient_arrival"
    assert first_event.payload == payload
    assert first_event.status == "pending"

    # 2. Repeating the same logical event returns the existing record.
    duplicate_event = scheduler.schedule_at(
        run_id=run.id,
        event_type="patient_arrival",
        idempotency_key=event_key,
        scheduled_at=run.simulated_time,
        payload=payload,
    )

    assert duplicate_event.id == first_event.id

    # 3. Reusing the key with different data must be rejected.
    with pytest.raises(ValueError, match="Idempotency key"):
        scheduler.schedule_at(
            run_id=run.id,
            event_type="emergency_arrival",
            idempotency_key=event_key,
            scheduled_at=run.simulated_time,
            payload=payload,
        )

    # 4. Schedule an event after a simulated delay.
    delayed_event = scheduler.schedule_after(
        run_id=run.id,
        event_type="appointment_booking",
        idempotency_key=f"appointment-{uuid4().hex}",
        delay_seconds=300,
        payload={
            "patient_id": str(uuid4()),
            "doctor_id": str(uuid4()),
            "department_id": str(uuid4()),
            "appointment_time": (
                run.simulated_time + timedelta(minutes=5)
            ).isoformat(),
            "appointment_type": "Consultation",
        },
    )

    assert delayed_event.scheduled_at == (
        run.simulated_time + timedelta(seconds=300)
    )

    # 5. A timestamp without timezone information must be rejected.
    with pytest.raises(SimulationSchedulerError):
        scheduler.schedule_at(
            run_id=run.id,
            event_type="patient_arrival",
            idempotency_key=f"naive-{uuid4().hex}",
            scheduled_at=datetime.now(),
        )

    # 6. Scheduling before the simulated clock must be rejected.
    with pytest.raises(
        SimulationSchedulerError,
        match="before the current simulated time",
    ):
        scheduler.schedule_at(
            run_id=run.id,
            event_type="patient_arrival",
            idempotency_key=f"past-{uuid4().hex}",
            scheduled_at=run.simulated_time - timedelta(seconds=1),
        )

    # 7. Verify event history.
    history = scheduler.db.query(SimulationEventRecord).filter(
        SimulationEventRecord.run_id == run.id,
        SimulationEventRecord.hospital_id == hospital.id,
    ).all()

    assert len(history) == 2

    history_ids = {event.id for event in history}
    assert first_event.id in history_ids
    assert delayed_event.id in history_ids

    # 8. Pause the run and reject further scheduling.
    service = SimulationService(db_session)
    service.pause(run.id, hospital.id)

    with pytest.raises(SimulationSchedulerError):
        scheduler.schedule_after(
            run_id=run.id,
            event_type="patient_arrival",
            idempotency_key=f"paused-{uuid4().hex}",
            delay_seconds=60,
        )

    # Verify no event was created by the rejected operation.
    db_session.expire_all()

    persisted_events = db_session.scalars(
        select(SimulationEventRecord).where(
            SimulationEventRecord.run_id == run.id
        )
    ).all()

    assert len(persisted_events) == 2
