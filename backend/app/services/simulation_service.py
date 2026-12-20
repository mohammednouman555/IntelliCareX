
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.simulation_repository import SimulationRepository
from app.db.models.simulation import (
    SimulationEventActionRecord,
    SimulationEventRecord,
)
from app.schemas.simulation import (
    SimulationConfigurationUpdate,
    SimulationSettings,
    SimulationStatus,
)

from app.services.simulation_clock_service import (
    SimulationClockService,
)
from app.services.simulation_workload_generator import (
    SimulationWorkloadGenerator,
)


class SimulationServiceError(Exception):
    """Raised when a simulation operation is invalid."""


class SimulationService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = SimulationRepository(db)
        self.workload_generator = SimulationWorkloadGenerator()

    def _commit(self, obj):
        try:
            self.db.commit()
            self.db.refresh(obj)
            return obj
        except Exception:
            self.db.rollback()
            raise

    def create_configuration(self, data):
        try:
            configuration = self.repository.create_configuration(
                data.model_dump()
            )
            return self._commit(configuration)
        except Exception:
            self.db.rollback()
            raise

    def list_configurations(self, hospital_id: UUID):
        return self.repository.list_configurations(hospital_id)

    def update_configuration(
        self,
        configuration_id: UUID,
        hospital_id: UUID,
        data: SimulationConfigurationUpdate,
    ):
        configuration = self.repository.get_configuration(
            configuration_id,
            hospital_id,
        )
        if configuration is None:
            self.db.rollback()
            raise SimulationServiceError("Simulation configuration not found.")

        for field, value in data.model_dump(
            exclude_unset=True,
            exclude_none=True,
        ).items():
            setattr(configuration, field, value)
        try:
            self.repository.save_configuration(configuration)
            return self._commit(configuration)
        except Exception:
            self.db.rollback()
            raise

    def create_run(self, configuration_id: UUID, hospital_id: UUID):
        config = self.repository.get_configuration(configuration_id)

        if not config or config.hospital_id != hospital_id:
            self.db.rollback()
            raise SimulationServiceError(
                "Configuration not found for this hospital."
            )
        if not config.is_active:
            self.db.rollback()
            raise SimulationServiceError(
                "Inactive simulation configurations cannot start new runs."
            )

        try:
            run = self.repository.create_run({
                "configuration_id": config.id,
                "hospital_id": config.hospital_id,
                "speed_multiplier": config.speed_multiplier,
                "duration_minutes": config.duration_minutes,
                "settings_snapshot": config.settings or {},
            })
            return self._commit(run)
        except Exception:
            self.db.rollback()
            raise

    def list_runs(self, hospital_id: UUID):
        return self.repository.list_runs(hospital_id)

    def list_events(
        self,
        run_id: UUID,
        hospital_id: UUID,
        status: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ):
        self.get_run(run_id, hospital_id)
        return self.repository.list_events(
            run_id,
            hospital_id,
            status=status,
            event_type=event_type,
            limit=limit,
            offset=offset,
        )

    def list_event_actions(
        self,
        event_id: UUID,
        run_id: UUID,
        hospital_id: UUID,
    ):
        return self.repository.list_event_actions(
            event_id, run_id, hospital_id
        )

    def requeue_event(
        self,
        event_id: UUID,
        run_id: UUID,
        hospital_id: UUID,
        actor_user_id: UUID | None,
        reason: str,
    ):
        reason = reason.strip()
        if not reason or len(reason) > 1000:
            raise SimulationServiceError(
                "A requeue reason between 1 and 1000 characters is required."
            )
        run = self.repository.get_run(run_id, hospital_id, for_update=True)
        if run is None:
            self.db.rollback()
            raise SimulationServiceError("Simulation run not found.")
        if run.status not in (
            SimulationStatus.RUNNING,
            SimulationStatus.PAUSED,
        ):
            self.db.rollback()
            raise SimulationServiceError(
                "Only running or paused simulation events can be requeued."
            )

        event = (
            self.db.query(SimulationEventRecord)
            .filter(
                SimulationEventRecord.id == event_id,
                SimulationEventRecord.run_id == run_id,
                SimulationEventRecord.hospital_id == hospital_id,
            )
            .with_for_update()
            .one_or_none()
        )
        if event is None:
            self.db.rollback()
            raise SimulationServiceError("Simulation event not found.")
        if event.status != "failed":
            self.db.rollback()
            raise SimulationServiceError(
                "Only failed simulation events can be requeued."
            )

        failure_reason = event.error_message
        previous_attempts = event.attempts
        event.status = "pending"
        event.attempts = 0
        event.claimed_at = None
        event.claimed_by = None
        event.claim_token = None
        event.processed_at = None
        event.error_message = None
        self.db.add(
            SimulationEventActionRecord(
                event_id=event.id,
                hospital_id=event.hospital_id,
                action="requeued",
                actor_user_id=actor_user_id,
                reason=reason,
                failure_reason=failure_reason,
                previous_attempts=previous_attempts,
            )
        )
        return self._commit(event)

    def list_workers(self):
        now = self._now()
        inactive_after = timedelta(seconds=30)
        return [
            {
                "worker_id": worker.worker_id,
                "hostname": worker.hostname,
                "process_id": worker.process_id,
                "status": worker.status,
                "health_status": (
                    "healthy"
                    if (
                        worker.status != "stopped"
                        and worker.last_heartbeat_at >= now - inactive_after
                    )
                    else "inactive"
                ),
                "started_at": worker.started_at,
                "last_heartbeat_at": worker.last_heartbeat_at,
                "last_successful_event_at":
                    worker.last_successful_event_at,
                "last_successful_event_id":
                    worker.last_successful_event_id,
                "current_event_id": worker.current_event_id,
                "current_processing_started_at":
                    worker.current_processing_started_at,
                "last_error": worker.last_error,
            }
            for worker in self.repository.list_workers()
        ]

    def hospital_overview(self, hospital_id: UUID):
        return self.repository.hospital_overview(hospital_id)

    def get_run(self, run_id: UUID, hospital_id: UUID):
        run = self.repository.get_run(run_id, hospital_id)

        if not run:
            raise SimulationServiceError("Simulation run not found.")

        return run

    def _update(self, run_id, hospital_id, operation):
        run = self.repository.get_run(
            run_id,
            hospital_id,
            for_update=True,
        )

        if not run:
            self.db.rollback()
            raise SimulationServiceError(
                "Simulation run not found."
            )

        try:
            operation(run)
            if run.status in (
                SimulationStatus.COMPLETED,
                SimulationStatus.STOPPED,
            ):
                self.repository.cancel_pending_events(
                    run.id,
                    "Simulation run stopped or reached its configured duration.",
                )
            self.repository.save_run(run)
            return self._commit(run)
        except Exception:
            self.db.rollback()
            raise

    def start(self, run_id, hospital_id):
        return self._update(run_id, hospital_id, self._start)

    def pause(self, run_id, hospital_id):
        return self._update(run_id, hospital_id, self._pause)

    def resume(self, run_id, hospital_id):
        return self._update(run_id, hospital_id, self._resume)

    def stop(self, run_id, hospital_id):
        return self._update(run_id, hospital_id, self._stop)

    def update_speed(self, run_id, hospital_id, speed):
        return self._update(
            run_id,
            hospital_id,
            lambda run: self._change_speed(run, speed),
        )

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    def _start(self, run):
        if run.status != SimulationStatus.PENDING:
            raise SimulationServiceError(
                "Only pending runs can start."
            )

        wall_now = SimulationClockService.now()
        settings = SimulationSettings.model_validate(
            run.settings_snapshot or {}
        )
        simulated_start = settings.start_at or wall_now
        if (
            simulated_start.tzinfo is None
            or simulated_start.utcoffset() is None
        ):
            raise SimulationServiceError(
                "Historical replay start time must include a timezone."
            )
        simulated_start = simulated_start.astimezone(timezone.utc)

        run.status = SimulationStatus.RUNNING
        run.started_at = simulated_start
        run.simulated_time = simulated_start
        run.last_clock_tick_at = wall_now
        run.workload_cursor_at = (
            simulated_start if settings.workload.enabled else None
        )
        run.workload_sequence = 0
        run.workload_shifts_seeded = False

        self.workload_generator.generate_for_run(self.db, run)

    @staticmethod
    def _pause(run):
        if run.status != SimulationStatus.RUNNING:
            raise SimulationServiceError(
                "Only running runs can pause."
            )

        now = SimulationClockService.now()

        # Save elapsed simulated time before pausing.
        SimulationClockService.advance_run(run, now)

        if run.status == SimulationStatus.RUNNING:
            run.status = SimulationStatus.PAUSED
            run.last_clock_tick_at = None

    @staticmethod
    def _resume(run):
        if run.status != SimulationStatus.PAUSED:
            raise SimulationServiceError(
                "Only paused runs can resume."
            )

        now = SimulationClockService.now()

        run.status = SimulationStatus.RUNNING
        SimulationClockService.resume_run(run, now)

    @staticmethod
    def _stop(run):
        if run.status not in (
            SimulationStatus.PENDING,
            SimulationStatus.RUNNING,
            SimulationStatus.PAUSED,
        ):
            raise SimulationServiceError(
                "Run cannot be stopped."
            )

        now = SimulationClockService.now()

        if run.status == SimulationStatus.RUNNING:
            SimulationClockService.advance_run(run, now)

        if run.status != SimulationStatus.COMPLETED:
            run.status = SimulationStatus.STOPPED
            run.finished_at = now
            run.last_clock_tick_at = None

    @staticmethod
    def _change_speed(run, speed):
        if run.status not in (
            SimulationStatus.RUNNING,
            SimulationStatus.PAUSED,
        ):
            raise SimulationServiceError(
                "Speed can only change on active runs."
            )

        if not 0 < speed <= 100:
            raise SimulationServiceError(
                "Invalid simulation speed."
            )

        now = SimulationClockService.now()

        # Advance using the OLD speed before changing it.
        if run.status == SimulationStatus.RUNNING:
            SimulationClockService.advance_run(run, now)

        if run.status == SimulationStatus.COMPLETED:
            return

        run.speed_multiplier = speed

        if run.status == SimulationStatus.RUNNING:
            run.last_clock_tick_at = now