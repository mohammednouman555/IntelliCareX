
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.simulation import (
    SimulationEventRecord,
    SimulationRun,
)
from app.schemas.simulation import (
    SimulationStatus,
    validate_simulation_event_payload,
)


class SimulationEventEngine:

    @staticmethod
    def publish(
        db: Session,
        run_id: UUID,
        event_type: str,
        idempotency_key: str,
        payload: dict | None = None,
        scheduled_at: datetime | None = None,
    ):
        if not event_type or not event_type.strip() or len(event_type) > 100:
            raise ValueError("Invalid simulation event type.")
        if (
            not idempotency_key
            or not idempotency_key.strip()
            or len(idempotency_key) > 200
        ):
            raise ValueError("Invalid simulation event idempotency key.")

        run = db.query(SimulationRun).filter(
            SimulationRun.id == run_id
        ).first()

        if not run:
            raise ValueError("Simulation run not found.")

        if run.status != SimulationStatus.RUNNING:
            raise ValueError("Simulation run is not running.")
        if run.simulated_time is None:
            raise ValueError(
                "Simulation clock has not been initialized."
            )
        if (
            run.simulated_time.tzinfo is None
            or run.simulated_time.utcoffset() is None
        ):
            run.simulated_time = run.simulated_time.replace(
                tzinfo=timezone.utc
            )
        if payload is not None and not isinstance(payload, dict):
            raise ValueError("Simulation event payload must be an object.")
        if event_type in {
            "patient_arrival",
            "emergency_arrival",
            "appointment_booking",
            "appointment_check_in",
            "bed_allocation",
            "admission",
            "discharge",
            "staff_shift_start",
            "staff_shift_end",
        }:
            validate_simulation_event_payload(event_type, payload or {})

        effective_scheduled_at = scheduled_at or run.simulated_time
        if (
            effective_scheduled_at.tzinfo is None
            or effective_scheduled_at.utcoffset() is None
        ):
            raise ValueError("Scheduled timestamps must include a timezone.")
        if effective_scheduled_at < run.simulated_time:
            raise ValueError(
                "Event cannot be scheduled before the current simulated time."
            )
        started_at = run.started_at
        if started_at is not None:
            if started_at.tzinfo is None or started_at.utcoffset() is None:
                started_at = started_at.replace(tzinfo=timezone.utc)
            completion_time = started_at + timedelta(
                minutes=run.duration_minutes
            )
            if effective_scheduled_at >= completion_time:
                raise ValueError(
                    "Event must be scheduled before the simulation duration ends."
                )

        event = SimulationEventRecord(
            run_id=run.id,
            hospital_id=run.hospital_id,
            event_type=event_type,
            idempotency_key=idempotency_key,
            payload=payload or {},
            scheduled_at=effective_scheduled_at,
        )

        try:
            db.add(event)
            db.commit()
            db.refresh(event)
            return event

        except IntegrityError:
            db.rollback()

            existing = (
                db.query(SimulationEventRecord)
                .filter(
                    SimulationEventRecord.hospital_id == run.hospital_id,
                    SimulationEventRecord.idempotency_key == idempotency_key,
                )
                .first()
            )

            if existing is None:
                raise

            # An idempotency key must identify the same logical event.
            if (
                existing.run_id != run.id
                or existing.event_type != event_type
                or existing.payload != (payload or {})
                or existing.scheduled_at != effective_scheduled_at
            ):
                raise ValueError(
                    "Idempotency key already belongs to a different "
                    "simulation event."
                )

            return existing


    @staticmethod
    def history(
        db: Session,
        run_id: UUID,
        hospital_id: UUID,
        limit: int = 100,
    ):
        return (
            db.query(SimulationEventRecord)
            .filter(
                SimulationEventRecord.run_id == run_id,
                SimulationEventRecord.hospital_id == hospital_id,
            )
            .order_by(
                SimulationEventRecord.created_at.desc()
            )
            .limit(min(max(limit, 1), 500))
            .all()
        )
