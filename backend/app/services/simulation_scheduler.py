
from datetime import datetime, timedelta, timezone
import math
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models.simulation import SimulationRun
from app.schemas.simulation import (
    SimulationStatus,
    validate_simulation_event_payload,
)
from app.services.simulation_engine import SimulationEventEngine


class SimulationSchedulerError(Exception):
    """Raised when a simulation event cannot be scheduled."""


class SimulationScheduler:

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _validate_datetime(value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise SimulationSchedulerError(
                "Scheduled timestamps must include a timezone."
            )
        return value.astimezone(timezone.utc)

    @staticmethod
    def _completion_time(run: SimulationRun) -> datetime | None:
        if run.started_at is None:
            return None
        started_at = run.started_at
        if started_at.tzinfo is None or started_at.utcoffset() is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        return started_at + timedelta(minutes=run.duration_minutes)

    def _get_active_run(self, run_id: UUID) -> SimulationRun:
        run = (
            self.db.query(SimulationRun)
            .filter(SimulationRun.id == run_id)
            .with_for_update()
            .first()
        )

        if not run:
            raise SimulationSchedulerError(
                "Simulation run not found."
            )

        if run.status != SimulationStatus.RUNNING:
            raise SimulationSchedulerError(
                "Events can only be scheduled for running simulations."
            )

        if run.simulated_time is None:
            raise SimulationSchedulerError(
                "Simulation clock has not been initialized."
            )
        if (
            run.simulated_time.tzinfo is None
            or run.simulated_time.utcoffset() is None
        ):
            run.simulated_time = run.simulated_time.replace(
                tzinfo=timezone.utc
            )

        return run

    def schedule_at(
        self,
        run_id: UUID,
        event_type: str,
        idempotency_key: str,
        scheduled_at: datetime,
        payload: dict | None = None,
    ):
        if not event_type or not event_type.strip():
            raise SimulationSchedulerError(
                "Event type is required."
            )

        if not idempotency_key or not idempotency_key.strip():
            raise SimulationSchedulerError(
                "Idempotency key is required."
            )
        if payload is not None and not isinstance(payload, dict):
            raise SimulationSchedulerError(
                "Event payload must be an object."
            )
        try:
            validate_simulation_event_payload(event_type, payload or {})
        except ValueError as exc:
            raise SimulationSchedulerError(str(exc)) from exc

        scheduled_at = self._validate_datetime(scheduled_at)

        run = self._get_active_run(run_id)

        if scheduled_at < run.simulated_time:
            raise SimulationSchedulerError(
                "Event cannot be scheduled before the current simulated time."
            )
        completion_time = self._completion_time(run)
        if completion_time is not None and scheduled_at >= completion_time:
            raise SimulationSchedulerError(
                "Event must be scheduled before the simulation duration ends."
            )

        return SimulationEventEngine.publish(
            db=self.db,
            run_id=run.id,
            event_type=event_type,
            idempotency_key=idempotency_key,
            payload=payload,
            scheduled_at=scheduled_at,
        )

    def schedule_after(
        self,
        run_id: UUID,
        event_type: str,
        idempotency_key: str,
        delay_seconds: float,
        payload: dict | None = None,
    ):
        if (
            not isinstance(delay_seconds, (int, float))
            or not math.isfinite(delay_seconds)
            or delay_seconds < 0
        ):
            raise SimulationSchedulerError(
                "Event delay must be a finite non-negative number."
            )

        if not event_type or not event_type.strip():
            raise SimulationSchedulerError("Event type is required.")
        if not idempotency_key or not idempotency_key.strip():
            raise SimulationSchedulerError("Idempotency key is required.")
        if payload is not None and not isinstance(payload, dict):
            raise SimulationSchedulerError("Event payload must be an object.")
        try:
            validate_simulation_event_payload(event_type, payload or {})
        except ValueError as exc:
            raise SimulationSchedulerError(str(exc)) from exc

        run = self._get_active_run(run_id)
        completion_time = self._completion_time(run)
        if completion_time is not None:
            remaining_seconds = (
                completion_time - run.simulated_time
            ).total_seconds()
            if delay_seconds >= remaining_seconds:
                raise SimulationSchedulerError(
                    "Event must be scheduled before the simulation duration ends."
                )

        scheduled_at = run.simulated_time + timedelta(
            seconds=delay_seconds
        )

        return SimulationEventEngine.publish(
            db=self.db,
            run_id=run.id,
            event_type=event_type,
            idempotency_key=idempotency_key,
            payload=payload,
            scheduled_at=scheduled_at,
        )
