
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.db.models.hospital import Hospital
from app.db.models.simulation import (
    SimulationEventActionRecord,
    SimulationEventRecord,
    SimulationRun,
    SimulationWorkerRecord,
)
from app.db.session import engine
from app.schemas.simulation import SimulationConfigurationCreate
from app.services.simulation_engine import SimulationEventEngine
from app.services.simulation_service import SimulationService
from app.services.simulation_worker import SimulationWorker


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
        name=f"Worker Test Hospital {suffix}",
        code=f"WRK-{suffix}",
        city="Hyderabad",
    )
    db.add(hospital)
    db.flush()

    service = SimulationService(db)

    configuration = service.create_configuration(
        SimulationConfigurationCreate(
            hospital_id=str(hospital.id),
            name=f"Worker Test Configuration {suffix}",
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


def create_test_worker(
    db: Session,
    handlers=None,
    max_attempts=3,
    worker_id=None,
):
    """Bind worker sessions to the fixture's rollback-only connection."""
    connection = db.connection()

    test_session_factory = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        join_transaction_mode="create_savepoint",
    )

    worker = SimulationWorker(
        handlers=handlers,
        max_attempts=max_attempts,
        session_factory=test_session_factory,
        worker_id=worker_id,
    )

    # Keep integration tests from advancing unrelated running simulations.
    worker._advance_one_run = lambda session, now: False

    return worker


def create_event(db: Session, run, event_type, payload=None, delay=0):
    scheduled_at = run.simulated_time + timedelta(seconds=delay)

    return SimulationEventEngine.publish(
        db=db,
        run_id=run.id,
        event_type=event_type,
        idempotency_key=f"worker-test-{uuid4().hex}",
        payload=payload or {},
        scheduled_at=scheduled_at,
    )


def test_worker_processes_due_event_and_leaves_future_event_pending(
    db_session: Session,
):
    hospital, run = create_running_simulation(db_session)

    due_event = create_event(
        db_session,
        run,
        "test_success",
        {"message": "process this event"},
    )

    future_event = create_event(
        db_session,
        run,
        "test_future",
        {"message": "not due yet"},
        delay=1800,
    )

    handled_event_ids = []

    def success_handler(db, event):
        handled_event_ids.append(event.id)

    worker = create_test_worker(
        db_session,
        handlers={"test_success": success_handler},
    )

    # Process the due event.
    assert worker.process_one() is True

    db_session.expire_all()

    processed_event = db_session.get(
        SimulationEventRecord,
        due_event.id,
    )
    pending_event = db_session.get(
        SimulationEventRecord,
        future_event.id,
    )
    persisted_run = db_session.get(SimulationRun, run.id)

    assert handled_event_ids == [due_event.id]

    assert processed_event.status == "processed"
    assert processed_event.attempts == 1
    assert processed_event.claimed_at is None
    assert processed_event.processed_at is not None
    assert processed_event.error_message is None

    assert pending_event.status == "pending"
    assert pending_event.attempts == 0
    assert pending_event.processed_at is None

    assert persisted_run.events_generated == 1
    worker_record = db_session.get(
        SimulationWorkerRecord, worker.worker_id
    )
    assert worker_record.status == "idle"
    assert worker_record.last_successful_event_at is not None
    assert worker_record.last_successful_event_id == due_event.id
    assert worker_record.current_event_id is None

    # The future event must not be claimed prematurely.
    assert worker.process_one() is False

    db_session.expire_all()

    pending_event = db_session.get(
        SimulationEventRecord,
        future_event.id,
    )

    assert pending_event.status == "pending"
    assert pending_event.attempts == 0


def test_worker_retries_failed_handler_and_marks_event_failed(
    db_session: Session,
):
    hospital, run = create_running_simulation(db_session)

    event = create_event(
        db_session,
        run,
        "test_failure",
        {"message": "this handler will fail"},
    )

    handler_calls = []

    def failing_handler(db, event):
        handler_calls.append(event.id)
        raise ValueError("Intentional worker integration test failure.")

    worker = create_test_worker(
        db_session,
        handlers={"test_failure": failing_handler},
        max_attempts=2,
    )

    # First failure should return the event to pending.
    assert worker.process_one() is False

    db_session.expire_all()

    persisted_event = db_session.get(
        SimulationEventRecord,
        event.id,
    )

    assert persisted_event.status == "pending"
    assert persisted_event.attempts == 1
    assert persisted_event.claimed_at is None
    assert "Intentional worker integration test failure." in (
        persisted_event.error_message
    )

    # Second failure should exhaust the retry limit.
    assert worker.process_one() is False

    db_session.expire_all()

    persisted_event = db_session.get(
        SimulationEventRecord,
        event.id,
    )
    persisted_run = db_session.get(SimulationRun, run.id)

    assert handler_calls == [event.id, event.id]
    assert persisted_event.status == "failed"
    assert persisted_event.attempts == 2
    assert persisted_event.claimed_at is None
    assert persisted_event.processed_at is None

    # Failed events must not count as successfully generated events.
    assert persisted_run.events_generated == 0
    assert db_session.query(SimulationEventActionRecord).filter(
        SimulationEventActionRecord.event_id == event.id,
        SimulationEventActionRecord.action == "processing_failed",
    ).count() == 2


def test_failed_event_requeue_resets_attempts_and_preserves_audit(
    db_session: Session,
):
    hospital, run = create_running_simulation(db_session)
    event = create_event(
        db_session, run, "test_failure", {"message": "retry me"}
    )
    def failing_handler(_db, _event):
        raise ValueError("failure retained for audit")

    worker = create_test_worker(
        db_session,
        handlers={"test_failure": failing_handler},
        max_attempts=1,
        worker_id="requeue-test-worker",
    )
    assert worker.process_one() is False
    db_session.expire_all()

    service = SimulationService(db_session)
    requeued = service.requeue_event(
        event.id,
        run.id,
        hospital.id,
        actor_user_id=None,
        reason="Retry after correcting the scenario input.",
    )

    assert requeued.status == "pending"
    assert requeued.attempts == 0
    assert requeued.error_message is None
    action = (
        db_session.query(SimulationEventActionRecord)
        .filter(
            SimulationEventActionRecord.event_id == event.id,
            SimulationEventActionRecord.action == "requeued",
        )
        .one()
    )
    assert action.previous_attempts == 1
    assert action.failure_reason == "failure retained for audit"
    assert action.reason == "Retry after correcting the scenario input."


def test_worker_recovers_abandoned_claim_and_tracks_heartbeat(
    db_session: Session,
):
    hospital, run = create_running_simulation(db_session)
    event = create_event(db_session, run, "test_success", {"ok": True})
    stale_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    stale_worker = SimulationWorkerRecord(
        worker_id="crashed-worker",
        hostname="test-host",
        process_id=1,
        status="processing",
        started_at=stale_at - timedelta(hours=1),
        last_heartbeat_at=stale_at,
        current_event_id=event.id,
        current_processing_started_at=stale_at,
    )
    event.status = "processing"
    event.attempts = 1
    event.claimed_at = stale_at
    event.claimed_by = stale_worker.worker_id
    event.claim_token = uuid4()
    db_session.add(stale_worker)
    db_session.flush()

    worker = create_test_worker(
        db_session,
        handlers={"test_success": lambda _db, _event: None},
        worker_id="recovery-worker",
    )
    assert worker.process_one() is True
    db_session.expire_all()

    persisted_event = db_session.get(SimulationEventRecord, event.id)
    recovered_worker = db_session.get(
        SimulationWorkerRecord, worker.worker_id
    )
    assert persisted_event.status == "processed"
    assert persisted_event.claimed_by is None
    assert recovered_worker.last_heartbeat_at is not None
    assert recovered_worker.last_successful_event_at is not None
    assert recovered_worker.last_successful_event_id == event.id
    assert recovered_worker.status == "idle"
    recovery_action = (
        db_session.query(SimulationEventActionRecord)
        .filter(
            SimulationEventActionRecord.event_id == event.id,
            SimulationEventActionRecord.action == "lease_recovered",
        )
        .one()
    )
    assert recovery_action.previous_attempts == 1
    assert "lease expired" in recovery_action.failure_reason
    worker_health = {
        item["worker_id"]: item["health_status"]
        for item in SimulationService(db_session).list_workers()
    }
    assert worker_health["crashed-worker"] == "inactive"
    assert worker_health[worker.worker_id] == "healthy"


def test_multiple_workers_cannot_claim_the_same_due_event(
    db_session: Session,
):
    _hospital, run = create_running_simulation(db_session)
    create_event(db_session, run, "test_success", {"ok": True})

    first_worker = create_test_worker(
        db_session, worker_id="claim-worker-one"
    )
    second_worker = create_test_worker(
        db_session, worker_id="claim-worker-two"
    )
    now = datetime.now(timezone.utc)
    first_db = first_worker.session_factory()
    second_db = second_worker.session_factory()
    try:
        first_worker._ensure_worker_record(first_db, now)
        second_worker._ensure_worker_record(second_db, now)
        first_claim = first_worker._claim_due_event(
            first_db, now, now - timedelta(minutes=5)
        )
        second_claim = second_worker._claim_due_event(
            second_db, now, now - timedelta(minutes=5)
        )
    finally:
        first_db.close()
        second_db.close()

    assert first_claim is not None
    assert second_claim is None
