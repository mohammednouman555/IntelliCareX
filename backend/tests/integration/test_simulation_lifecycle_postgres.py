
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.api.v1.endpoints.simulation import router as simulation_router
from app.db.models.hospital import Hospital
from app.db.models.simulation import SimulationEventRecord, SimulationRun
from app.db.session import engine, get_db
from app.schemas.simulation import (
    SimulationConfigurationCreate,
    SimulationStatus,
)
from app.services.simulation_service import (
    SimulationService,
    SimulationServiceError,
)
from app.services.simulation_engine import SimulationEventEngine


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


def test_postgres_simulation_run_lifecycle(db_session: Session):
    # Arrange: create an isolated hospital.
    suffix = uuid4().hex

    hospital = Hospital(
        name=f"Simulation Test Hospital {suffix}",
        code=f"SIM-{suffix}",
        city="Hyderabad",
    )
    db_session.add(hospital)
    db_session.flush()

    hospital_id = hospital.id

    service = SimulationService(db_session)

    # 1. Create and persist a configuration.
    configuration_data = SimulationConfigurationCreate(
        hospital_id=str(hospital_id),
        name=f"Lifecycle Test {suffix}",
        speed_multiplier=1.0,
        duration_minutes=60,
        settings={},
    )

    configuration = service.create_configuration(
        configuration_data
    )

    assert configuration.id is not None
    assert configuration.hospital_id == hospital_id
    assert configuration.is_active is True

    # 2. Create a pending run.
    run = service.create_run(
        configuration_id=configuration.id,
        hospital_id=hospital_id,
    )

    run_id = run.id

    assert run.status == SimulationStatus.PENDING
    assert run.simulated_time is None
    assert run.last_clock_tick_at is None

    # 3. Start the run and initialize its persistent clock.
    run = service.start(run_id, hospital_id)

    assert run.status == SimulationStatus.RUNNING
    assert run.started_at is not None
    assert run.simulated_time is not None
    assert run.last_clock_tick_at is not None

    # 4. Pause and verify the clock checkpoint is cleared.
    run = service.pause(run_id, hospital_id)

    paused_simulated_time = run.simulated_time

    assert run.status == SimulationStatus.PAUSED
    assert paused_simulated_time is not None
    assert run.last_clock_tick_at is None

    # 5. Resume without losing simulated time.
    run = service.resume(run_id, hospital_id)

    assert run.status == SimulationStatus.RUNNING
    assert run.simulated_time == paused_simulated_time
    assert run.last_clock_tick_at is not None

    # 6. Change speed while running.
    run = service.update_speed(
        run_id,
        hospital_id,
        speed=10.0,
    )

    assert run.speed_multiplier == 10.0
    assert run.status == SimulationStatus.RUNNING
    assert run.last_clock_tick_at is not None

    # 7. Stop and verify final state.
    run = service.stop(run_id, hospital_id)

    assert run.status == SimulationStatus.STOPPED
    assert run.finished_at is not None
    assert run.simulated_time is not None
    assert run.last_clock_tick_at is None

    # 8. Verify the final state was persisted in PostgreSQL.
    db_session.expire_all()

    persisted_run = db_session.get(SimulationRun, run_id)

    assert persisted_run is not None
    assert persisted_run.status == SimulationStatus.STOPPED
    assert persisted_run.speed_multiplier == 10.0
    assert persisted_run.started_at is not None
    assert persisted_run.finished_at is not None
    assert persisted_run.simulated_time is not None
    assert persisted_run.last_clock_tick_at is None

    # 9. A stopped run cannot be started again.
    with pytest.raises(SimulationServiceError):
        service.start(run_id, hospital_id)


def test_duration_completion_cancels_pending_events(db_session: Session):
    suffix = uuid4().hex
    hospital = Hospital(
        name=f"Simulation Completion Hospital {suffix}",
        code=f"SCM-{suffix}",
        city="Hyderabad",
    )
    db_session.add(hospital)
    db_session.flush()

    service = SimulationService(db_session)
    configuration = service.create_configuration(
        SimulationConfigurationCreate(
            hospital_id=hospital.id,
            name=f"Completion Test {suffix}",
            duration_minutes=1,
        )
    )
    run = service.create_run(configuration.id, hospital.id)
    run = service.start(run.id, hospital.id)

    event = SimulationEventEngine.publish(
        db_session,
        run.id,
        "patient_arrival",
        f"completion-{suffix}",
        payload={},
        scheduled_at=run.simulated_time + timedelta(seconds=30),
    )
    run.last_clock_tick_at -= timedelta(minutes=2)

    completed = service.pause(run.id, hospital.id)

    assert completed.status == SimulationStatus.COMPLETED
    assert completed.simulated_time == (
        completed.started_at + timedelta(minutes=1)
    )

    db_session.refresh(event)
    assert event.status == "cancelled"
    assert event.processed_at is not None


def test_historical_replay_starts_at_configured_timezone_aware_time(
    db_session: Session,
):
    suffix = uuid4().hex
    hospital = Hospital(
        name=f"Historical Replay Hospital {suffix}",
        code=f"HRP-{suffix}",
        city="Hyderabad",
    )
    db_session.add(hospital)
    db_session.flush()

    historical_start = datetime(
        2020, 3, 8, 1, 30, tzinfo=timezone.utc
    )
    service = SimulationService(db_session)
    configuration = service.create_configuration(
        SimulationConfigurationCreate(
            hospital_id=hospital.id,
            name=f"Historical Replay {suffix}",
            duration_minutes=120,
            settings={
                "start_at": historical_start.isoformat(),
                "workload": {"enabled": False},
            },
        )
    )
    run = service.create_run(configuration.id, hospital.id)
    run = service.start(run.id, hospital.id)

    assert run.started_at == historical_start
    assert run.simulated_time == historical_start
    assert run.last_clock_tick_at > historical_start


def test_hospital_overview_api_is_scoped_and_returns_metrics(
    db_session: Session,
):
    suffix = uuid4().hex
    hospital = Hospital(
        name=f"Simulation API Hospital {suffix}",
        code=f"SAPI-{suffix}",
        city="Hyderabad",
    )
    db_session.add(hospital)
    db_session.flush()

    service = SimulationService(db_session)
    service.create_configuration(
        SimulationConfigurationCreate(
            hospital_id=hospital.id,
            name=f"API Configuration {suffix}",
        )
    )

    current_user = SimpleNamespace(
        role="HospitalAdmin",
        hospital_id=hospital.id,
    )
    app = FastAPI()
    app.include_router(simulation_router)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: current_user

    try:
        response = TestClient(app).get(
            "/simulation/overview",
            params={"hospital_id": str(hospital.id)},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200, response.text
    assert response.json()["hospital_id"] == str(hospital.id)
    assert response.json()["configurations"] == 1
    assert response.json()["active_runs"] == 0
