from datetime import datetime, timedelta, timezone

from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.services.simulation_worker import SimulationWorker


def test_due_event_claim_locks_one_run_and_orders_its_processing_events():
    worker = SimulationWorker(session_factory=lambda: None)
    now = datetime.now(timezone.utc)
    query = worker._due_event_query(
        Session(),
        now,
        now - timedelta(seconds=worker.lease_seconds),
    )

    statement = str(
        query.statement.compile(dialect=postgresql.dialect())
    )

    assert "FOR UPDATE OF simulation_runs SKIP LOCKED" in statement
    assert "simulation_events_1.status" in statement
    assert "NOT (EXISTS" in statement
    assert "simulation_events_2.scheduled_at" in statement
    assert "simulation_events_2.created_at" in statement
    assert "simulation_events_2.id < simulation_events.id" in statement
    assert (
        "ORDER BY simulation_events.scheduled_at ASC, "
        "simulation_events.created_at ASC, simulation_events.id ASC"
        in statement
    )
