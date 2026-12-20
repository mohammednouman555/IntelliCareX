import os
from threading import Event, Thread
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.hospital import Hospital
from app.db.models.simulation import (
    SimulationConfiguration,
    SimulationEventActionRecord,
    SimulationEventRecord,
    SimulationRun,
    SimulationWorkerRecord,
)
from app.db.session import SessionLocal
from app.schemas.simulation import SimulationConfigurationCreate
from app.services.simulation_engine import SimulationEventEngine
from app.services.simulation_service import SimulationService
from app.services.simulation_worker import SimulationWorker


@pytest.mark.skipif(
    os.getenv("INTELLICAREX_RUN_CONCURRENCY_TESTS") != "1",
    reason="Requires explicit approval for committed test-only rows.",
)
def test_workers_do_not_execute_the_same_event_concurrently():
    if settings.database_url.database != "intellicarex_test":
        pytest.fail(
            "Safety check failed: configured database must be "
            "intellicarex_test."
        )

    setup_db: Session = SessionLocal()
    hospital_id = None
    configuration_id = None
    run_id = None
    event_ids = []
    worker_ids = [f"concurrency-test-{uuid4()}" for _ in range(2)]
    entered_handler = Event()
    release_handler = Event()
    handler_calls = []
    first_result = []
    worker_thread = None
    safe_database = False

    try:
        database_name = setup_db.execute(
            text("SELECT current_database()")
        ).scalar_one()
        if database_name != "intellicarex_test":
            pytest.fail(
                "Safety check failed: expected intellicarex_test, "
                f"connected to {database_name!r}."
            )
        safe_database = True

        suffix = uuid4().hex
        hospital = Hospital(
            name=f"Concurrency Test Hospital {suffix}",
            code=f"CON-{suffix}",
            city="Test",
        )
        setup_db.add(hospital)
        setup_db.flush()
        hospital_id = hospital.id

        service = SimulationService(setup_db)
        configuration = service.create_configuration(
            SimulationConfigurationCreate(
                hospital_id=hospital.id,
                name=f"Concurrency Test {suffix}",
                duration_minutes=60,
                settings={"workload": {"enabled": False}},
            )
        )
        configuration_id = configuration.id
        run = service.create_run(configuration.id, hospital.id)
        run = service.start(run.id, hospital.id)
        run_id = run.id
        first_event = SimulationEventEngine.publish(
            setup_db,
            run.id,
            "concurrency_test",
            f"concurrency:{suffix}:first",
            payload={},
            scheduled_at=run.simulated_time,
        )
        second_event = SimulationEventEngine.publish(
            setup_db,
            run.id,
            "concurrency_test",
            f"concurrency:{suffix}:second",
            payload={},
            scheduled_at=run.simulated_time,
        )
        event_ids = [first_event.id, second_event.id]
        ordered_events = sorted(
            (first_event, second_event),
            key=lambda event_record: (
                event_record.scheduled_at,
                event_record.created_at,
                event_record.id.int,
            ),
        )
        ordered_event_ids = [
            event_record.id for event_record in ordered_events
        ]
        first_expected_event_id, second_expected_event_id = ordered_event_ids

        def blocking_handler(_db, event_record):
            handler_calls.append(event_record.id)
            if event_record.id == first_expected_event_id:
                entered_handler.set()
            if (
                event_record.id == first_expected_event_id
                and not release_handler.wait(timeout=10)
            ):
                raise TimeoutError("Concurrent worker test timed out.")

        first_worker = SimulationWorker(
            handlers={"concurrency_test": blocking_handler},
            session_factory=SessionLocal,
            worker_id=worker_ids[0],
        )
        second_worker = SimulationWorker(
            handlers={"concurrency_test": blocking_handler},
            session_factory=SessionLocal,
            worker_id=worker_ids[1],
        )
        for worker in (first_worker, second_worker):
            worker._advance_one_run = lambda _db, _now: False
            worker.workload_generator.generate_one = lambda _db: False

        def process_with_first_worker():
            first_result.append(first_worker.process_one())

        worker_thread = Thread(
            target=process_with_first_worker, daemon=True
        )
        worker_thread.start()
        assert entered_handler.wait(timeout=10)
        setup_db.expire_all()
        active_worker = setup_db.get(
            SimulationWorkerRecord, worker_ids[0]
        )
        assert active_worker.status == "processing"
        assert active_worker.current_event_id == first_expected_event_id
        assert second_worker.process_one() is False
        assert handler_calls == [first_expected_event_id]
        release_handler.set()
        worker_thread.join(timeout=10)

        assert not worker_thread.is_alive()
        assert first_result == [True]
        assert handler_calls == [first_expected_event_id]
        setup_db.expire_all()
        assert setup_db.get(
            SimulationEventRecord, first_expected_event_id
        ).status == "processed"
        assert setup_db.get(
            SimulationEventRecord, second_expected_event_id
        ).status == "pending"

        assert second_worker.process_one() is True
        assert handler_calls == ordered_event_ids
        setup_db.expire_all()
        assert setup_db.get(
            SimulationEventRecord, second_expected_event_id
        ).status == "processed"
    finally:
        release_handler.set()
        if worker_thread is not None:
            worker_thread.join()
        if safe_database:
            try:
                if event_ids:
                    setup_db.query(SimulationEventActionRecord).filter(
                        SimulationEventActionRecord.event_id.in_(event_ids)
                    ).delete(synchronize_session=False)
                    setup_db.query(SimulationEventRecord).filter(
                        SimulationEventRecord.id.in_(event_ids)
                    ).delete(synchronize_session=False)
                setup_db.query(SimulationWorkerRecord).filter(
                    SimulationWorkerRecord.worker_id.in_(worker_ids)
                ).delete(synchronize_session=False)
                if run_id is not None:
                    setup_db.query(SimulationRun).filter(
                        SimulationRun.id == run_id
                    ).delete(synchronize_session=False)
                if configuration_id is not None:
                    setup_db.query(SimulationConfiguration).filter(
                        SimulationConfiguration.id == configuration_id
                    ).delete(synchronize_session=False)
                if hospital_id is not None:
                    setup_db.query(Hospital).filter(
                        Hospital.id == hospital_id
                    ).delete(synchronize_session=False)
                setup_db.commit()
            except Exception:
                setup_db.rollback()
                raise
        setup_db.close()
