from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.db.models.simulation import SimulationEventRecord, SimulationRun
from app.schemas.simulation import (
    SimulationStatus,
    validate_simulation_event_payload,
)


def enqueue_simulation_event(
    db: Session,
    run: SimulationRun,
    event_type: str,
    idempotency_key: str,
    scheduled_at: datetime,
    payload: dict,
) -> SimulationEventRecord | None:
    if run.status != SimulationStatus.RUNNING:
        return None
    if scheduled_at.tzinfo is None or scheduled_at.utcoffset() is None:
        raise ValueError("Scheduled timestamps must include a timezone.")

    scheduled_at = scheduled_at.astimezone(timezone.utc)
    completion_time = None
    if run.started_at is not None:
        start = run.started_at
        if start.tzinfo is None or start.utcoffset() is None:
            start = start.replace(tzinfo=timezone.utc)
        completion_time = start + timedelta(minutes=run.duration_minutes)
    if completion_time is not None and scheduled_at >= completion_time:
        return None

    if not idempotency_key or len(idempotency_key) > 200:
        raise ValueError("Invalid simulation event idempotency key.")
    validate_simulation_event_payload(event_type, payload)

    existing = (
        db.query(SimulationEventRecord)
        .filter(
            SimulationEventRecord.hospital_id == run.hospital_id,
            SimulationEventRecord.idempotency_key == idempotency_key,
        )
        .one_or_none()
    )
    if existing is not None:
        if (
            existing.run_id != run.id
            or existing.event_type != event_type
            or existing.payload != payload
            or existing.scheduled_at != scheduled_at
        ):
            raise ValueError(
                "Idempotency key already belongs to a different "
                "simulation event."
            )
        return existing

    event = SimulationEventRecord(
        run_id=run.id,
        hospital_id=run.hospital_id,
        event_type=event_type,
        idempotency_key=idempotency_key,
        payload=payload,
        scheduled_at=scheduled_at,
    )
    db.add(event)
    db.flush()
    return event
