import logging
import os
import socket
from datetime import datetime, timedelta, timezone
from threading import Event, Thread
from uuid import uuid4

from sqlalchemy import and_, or_, update
from sqlalchemy.orm import Session, aliased

from app.db.models.simulation import (
    SimulationEventActionRecord,
    SimulationEventRecord,
    SimulationRun,
    SimulationWorkerRecord,
)
from app.db.session import SessionLocal
from app.schemas.simulation import SimulationStatus
from app.services.simulation_clock_service import SimulationClockService
from app.services.simulation_errors import SimulationEventRejected
from app.services.simulation_workload_generator import (
    SimulationWorkloadGenerator,
)

logger = logging.getLogger(__name__)


class SimulationWorker:
    """Processes events against each run's persisted simulated clock."""

    def __init__(
        self,
        handlers: dict | None = None,
        poll_interval: float = 1.0,
        max_attempts: int = 3,
        lease_seconds: int = 300,
        session_factory=None,
        worker_id: str | None = None,
    ):
        if poll_interval <= 0:
            raise ValueError("poll_interval must be greater than zero.")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1.")
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be greater than zero.")

        self.handlers = handlers or {}
        self.poll_interval = poll_interval
        self.max_attempts = max_attempts
        self.lease_seconds = lease_seconds
        self.session_factory = session_factory or SessionLocal
        self.hostname = socket.gethostname()[:100]
        if worker_id is not None and (
            not worker_id.strip() or len(worker_id) > 200
        ):
            raise ValueError("worker_id must contain 1 to 200 characters.")
        self.worker_id = worker_id or (
            f"{self.hostname}:{os.getpid()}:{uuid4()}"
        )
        self.process_id = os.getpid()
        self.workload_generator = SimulationWorkloadGenerator()
        self.running = False
        self._stop_event = Event()
        self._heartbeat_thread: Thread | None = None

    def register_handler(self, event_type: str, handler):
        if not callable(handler):
            raise ValueError("Event handler must be callable.")
        self.handlers[event_type] = handler

    @staticmethod
    def _status_value(status) -> str:
        return getattr(status, "value", status)

    def _ensure_worker_record(
        self, db: Session, now: datetime, starting: bool = False
    ):
        worker = (
            db.query(SimulationWorkerRecord)
            .filter(SimulationWorkerRecord.worker_id == self.worker_id)
            .with_for_update()
            .one_or_none()
        )
        if worker is None:
            worker = SimulationWorkerRecord(
                worker_id=self.worker_id,
                hostname=self.hostname,
                process_id=self.process_id,
                status="idle",
                started_at=now,
                last_heartbeat_at=now,
            )
            db.add(worker)
        else:
            worker.hostname = self.hostname
            worker.process_id = self.process_id
            worker.last_heartbeat_at = now
            if starting:
                worker.status = "idle"
                worker.current_event_id = None
                worker.current_processing_started_at = None
        db.commit()

    def _heartbeat_loop(self):
        interval = max(0.5, min(10.0, self.lease_seconds / 3))
        while not self._stop_event.wait(interval):
            db: Session = self.session_factory()
            try:
                db.execute(
                    update(SimulationWorkerRecord)
                    .where(
                        SimulationWorkerRecord.worker_id == self.worker_id
                    )
                    .values(last_heartbeat_at=datetime.now(timezone.utc))
                )
                db.commit()
            except Exception:
                db.rollback()
                logger.exception(
                    "Could not record worker heartbeat: %s", self.worker_id
                )
            finally:
                db.close()

    def _set_worker_state(
        self,
        db: Session,
        now: datetime,
        status: str,
        event_id=None,
        error: str | None = None,
        succeeded: bool = False,
        successful_event_id=None,
    ):
        worker = db.get(SimulationWorkerRecord, self.worker_id)
        if worker is None:
            return
        worker.status = status
        worker.last_heartbeat_at = now
        worker.current_event_id = event_id
        worker.current_processing_started_at = (
            now if event_id is not None else None
        )
        worker.last_error = error
        if succeeded:
            worker.last_successful_event_at = now
            worker.last_successful_event_id = successful_event_id

    def _claim_is_recoverable(self, db: Session, event, expired_lease):
        if event.claimed_at is not None and event.claimed_at >= expired_lease:
            return False
        if event.claimed_by is None:
            return True
        owner = db.get(SimulationWorkerRecord, event.claimed_by)
        return (
            owner is None
            or owner.status != "processing"
            or owner.last_heartbeat_at < expired_lease
        )

    def _fail_exhausted_events(self, db: Session, expired_lease: datetime):
        """Record and fail abandoned processing claims past the retry limit."""
        events = (
            db.query(SimulationEventRecord)
            .filter(
                SimulationEventRecord.status == "processing",
                SimulationEventRecord.attempts >= self.max_attempts,
                or_(
                    SimulationEventRecord.claimed_at.is_(None),
                    SimulationEventRecord.claimed_at < expired_lease,
                ),
            )
            .with_for_update(skip_locked=True)
            .all()
        )

        for event in events:
            if not self._claim_is_recoverable(db, event, expired_lease):
                continue
            failure_reason = (
                "Worker lease expired after maximum retry attempts."
            )
            event.status = "failed"
            event.claimed_at = None
            event.claimed_by = None
            event.claim_token = None
            event.error_message = failure_reason
            db.add(
                SimulationEventActionRecord(
                    event_id=event.id,
                    hospital_id=event.hospital_id,
                    action="lease_expired",
                    reason=failure_reason,
                    failure_reason=failure_reason,
                    previous_attempts=event.attempts,
                )
            )

        if events:
            db.commit()
            logger.warning(
                "Marked %s exhausted processing events failed.",
                sum(event.status == "failed" for event in events),
            )

    def _advance_one_run(self, db: Session, now: datetime) -> bool:
        """Advance one running run while holding its database row lock."""
        run = (
            db.query(SimulationRun)
            .filter(SimulationRun.status == SimulationStatus.RUNNING)
            .order_by(
                SimulationRun.last_clock_tick_at.asc().nullsfirst()
            )
            .with_for_update(skip_locked=True)
            .first()
        )

        if run is None:
            db.rollback()
            return False

        SimulationClockService.advance_run(run, now)
        if run.status == SimulationStatus.COMPLETED:
            db.query(SimulationEventRecord).filter(
                SimulationEventRecord.run_id == run.id,
                SimulationEventRecord.status == "pending",
            ).update(
                {
                    SimulationEventRecord.status: "cancelled",
                    SimulationEventRecord.processed_at: now,
                    SimulationEventRecord.error_message:
                        "Simulation duration completed before this event.",
                },
                synchronize_session=False,
            )
        db.commit()
        return True

    def _due_event_query(
        self, db: Session, now: datetime, expired_lease: datetime
    ):
        processing_event = aliased(SimulationEventRecord)
        earlier_processing_event = aliased(SimulationEventRecord)
        run_has_processing_event = (
            db.query(processing_event.id)
            .filter(
                processing_event.run_id == SimulationRun.id,
                processing_event.status == "processing",
            )
            .exists()
        )
        earlier_processing_event_exists = (
            db.query(earlier_processing_event.id)
            .filter(
                earlier_processing_event.run_id
                == SimulationEventRecord.run_id,
                earlier_processing_event.status == "processing",
                or_(
                    earlier_processing_event.scheduled_at
                    < SimulationEventRecord.scheduled_at,
                    and_(
                        earlier_processing_event.scheduled_at
                        == SimulationEventRecord.scheduled_at,
                        earlier_processing_event.created_at
                        < SimulationEventRecord.created_at,
                    ),
                    and_(
                        earlier_processing_event.scheduled_at
                        == SimulationEventRecord.scheduled_at,
                        earlier_processing_event.created_at
                        == SimulationEventRecord.created_at,
                        earlier_processing_event.id
                        < SimulationEventRecord.id,
                    ),
                ),
            )
            .exists()
        )
        owner_is_healthy = (
            db.query(SimulationWorkerRecord.worker_id)
            .filter(
                SimulationWorkerRecord.worker_id
                == SimulationEventRecord.claimed_by,
                SimulationWorkerRecord.status == "processing",
                SimulationWorkerRecord.last_heartbeat_at >= expired_lease,
            )
            .exists()
        )
        return (
            db.query(SimulationEventRecord)
            .join(
                SimulationRun,
                SimulationRun.id == SimulationEventRecord.run_id,
            )
            .filter(
                SimulationRun.status == SimulationStatus.RUNNING,
                SimulationEventRecord.scheduled_at
                <= SimulationRun.simulated_time,
                SimulationEventRecord.attempts < self.max_attempts,
                or_(
                    and_(
                        SimulationEventRecord.status == "pending",
                        ~run_has_processing_event,
                    ),
                    and_(
                        SimulationEventRecord.status == "processing",
                        or_(
                            SimulationEventRecord.claimed_at.is_(None)
                            | (
                                SimulationEventRecord.claimed_at
                                < expired_lease
                            )
                        ),
                        ~owner_is_healthy,
                        ~earlier_processing_event_exists,
                    ),
                ),
            )
            .order_by(
                SimulationEventRecord.scheduled_at.asc(),
                SimulationEventRecord.created_at.asc(),
                SimulationEventRecord.id.asc(),
            )
            .with_for_update(
                of=SimulationRun,
                skip_locked=True,
            )
        )

    def _claim_due_event(
        self, db: Session, now: datetime, expired_lease: datetime
    ):
        candidate = self._due_event_query(db, now, expired_lease).first()
        if candidate is None:
            db.rollback()
            return None

        event = (
            db.query(SimulationEventRecord)
            .filter(SimulationEventRecord.id == candidate.id)
            .with_for_update(skip_locked=True)
            .populate_existing()
            .one_or_none()
        )
        if event is None:
            db.rollback()
            return None

        if event.status == "pending":
            another_claim = (
                db.query(SimulationEventRecord.id)
                .filter(
                    SimulationEventRecord.run_id == event.run_id,
                    SimulationEventRecord.status == "processing",
                )
                .first()
            )
            if another_claim is not None:
                db.rollback()
                return None
        elif (
            event.status != "processing"
            or event.attempts >= self.max_attempts
            or not self._claim_is_recoverable(db, event, expired_lease)
        ):
            db.rollback()
            return None

        if event.status == "processing":
            failure_reason = (
                event.error_message
                or "Worker lease expired while the event was processing."
            )
            db.add(
                SimulationEventActionRecord(
                    event_id=event.id,
                    hospital_id=event.hospital_id,
                    action="lease_recovered",
                    reason=(
                        f"Recovered an abandoned claim from "
                        f"{event.claimed_by or 'an unknown worker'}."
                    ),
                    failure_reason=failure_reason,
                    previous_attempts=event.attempts,
                )
            )

        event.status = "processing"
        event.claimed_at = now
        event.claimed_by = self.worker_id
        event.claim_token = uuid4()
        event.attempts += 1
        event.error_message = None
        token = event.claim_token
        event_id = event.id
        self._set_worker_state(
            db, now, "processing", event_id=event_id
        )
        db.commit()

        return event_id, token

    def _record_rejected_event(self, event_id, claim_token, reason):
        db: Session = self.session_factory()
        try:
            event = db.get(SimulationEventRecord, event_id)
            if (
                event is not None
                and event.status == "processing"
                and event.claim_token == claim_token
                and event.claimed_by == self.worker_id
            ):
                now = datetime.now(timezone.utc)
                event.status = "cancelled"
                event.error_message = str(reason)[:2000]
                event.processed_at = now
                event.claimed_at = None
                event.claimed_by = None
                event.claim_token = None
                self._set_worker_state(
                    db, now, "idle", error=str(reason)[:2000]
                )
                db.commit()
            else:
                db.rollback()
        except Exception:
            db.rollback()
            logger.exception(
                "Could not record rejected event: %s", event_id
            )
        finally:
            db.close()

    def process_one(self) -> bool:
        db: Session = self.session_factory()
        event_id = None
        claim_token = None

        try:
            now = datetime.now(timezone.utc)
            self._ensure_worker_record(db, now)
            expired_lease = now - timedelta(seconds=self.lease_seconds)
            self._fail_exhausted_events(db, expired_lease)
            self._advance_one_run(db, now)
            self.workload_generator.generate_one(db)

            claim = self._claim_due_event(db, now, expired_lease)
            if claim is None:
                return False
            event_id, claim_token = claim

            handler_event = (
                db.query(SimulationEventRecord)
                .filter(SimulationEventRecord.id == event_id)
                .populate_existing()
                .one_or_none()
            )
            if handler_event is None:
                raise ValueError("Claimed event no longer exists.")
            handler = self.handlers.get(handler_event.event_type)
            if handler is None:
                raise ValueError(
                    f"No handler registered for event type: "
                    f"{handler_event.event_type}"
                )

            run = (
                db.query(SimulationRun)
                .filter(SimulationRun.id == handler_event.run_id)
                .with_for_update()
                .first()
            )
            db.refresh(handler_event)
            if (
                handler_event.status != "processing"
                or handler_event.claim_token != claim_token
                or handler_event.claimed_by != self.worker_id
            ):
                self._set_worker_state(
                    db, datetime.now(timezone.utc), "idle"
                )
                db.commit()
                return False

            if run is None:
                handler_event.status = "cancelled"
                handler_event.claimed_at = None
                handler_event.claimed_by = None
                handler_event.claim_token = None
                handler_event.processed_at = datetime.now(timezone.utc)
                self._set_worker_state(
                    db, datetime.now(timezone.utc), "idle"
                )
                db.commit()
                return True

            run_status = self._status_value(run.status)
            if run_status == SimulationStatus.PAUSED.value:
                handler_event.attempts = max(0, handler_event.attempts - 1)
                handler_event.status = "pending"
                handler_event.claimed_at = None
                handler_event.claimed_by = None
                handler_event.claim_token = None
                self._set_worker_state(
                    db, datetime.now(timezone.utc), "idle"
                )
                db.commit()
                return False

            if run_status != SimulationStatus.RUNNING.value:
                handler_event.status = "cancelled"
                handler_event.claimed_at = None
                handler_event.claimed_by = None
                handler_event.claim_token = None
                handler_event.processed_at = datetime.now(timezone.utc)
                self._set_worker_state(
                    db, datetime.now(timezone.utc), "idle"
                )
                db.commit()
                return True

            handler(db, handler_event)
            completed_at = datetime.now(timezone.utc)
            handler_event.status = "processed"
            handler_event.processed_at = completed_at
            handler_event.claimed_at = None
            handler_event.claimed_by = None
            handler_event.claim_token = None
            handler_event.error_message = None
            run.events_generated = (run.events_generated or 0) + 1
            self._set_worker_state(
                db,
                completed_at,
                "idle",
                succeeded=True,
                successful_event_id=handler_event.id,
            )
            db.commit()

            logger.info(
                "Processed simulation event %s (%s).",
                event_id,
                handler_event.event_type,
            )
            return True

        except SimulationEventRejected as exc:
            db.rollback()
            logger.info(
                "Rejected simulation event %s: %s", event_id, exc
            )
            if event_id is not None:
                self._record_rejected_event(
                    event_id, claim_token, str(exc)
                )
            return True

        except Exception as exc:
            db.rollback()
            logger.exception(
                "Simulation event processing failed: %s", event_id
            )

            if event_id is not None:
                try:
                    failed_event = db.get(
                        SimulationEventRecord, event_id
                    )
                    if (
                        failed_event is not None
                        and failed_event.status == "processing"
                        and failed_event.claim_token == claim_token
                        and failed_event.claimed_by == self.worker_id
                    ):
                        reason = str(exc)[:2000]
                        failed_event.error_message = reason
                        failed_event.claimed_at = None
                        failed_event.claimed_by = None
                        failed_event.claim_token = None
                        if failed_event.attempts >= self.max_attempts:
                            failed_event.status = "failed"
                        else:
                            failed_event.status = "pending"
                        db.add(
                            SimulationEventActionRecord(
                                event_id=failed_event.id,
                                hospital_id=failed_event.hospital_id,
                                action="processing_failed",
                                reason=reason,
                                failure_reason=reason,
                                previous_attempts=failed_event.attempts,
                            )
                        )
                        self._set_worker_state(
                            db,
                            datetime.now(timezone.utc),
                            "idle",
                            error=reason,
                        )
                        db.commit()
                    else:
                        db.rollback()

                except Exception:
                    db.rollback()
                    logger.exception(
                        "Could not record event failure: %s", event_id
                    )

            return False

        finally:
            db.close()

    def run_forever(self):
        self.running = True
        self._stop_event.clear()
        db: Session = self.session_factory()
        try:
            self._ensure_worker_record(
                db, datetime.now(timezone.utc), starting=True
            )
        finally:
            db.close()

        self._heartbeat_thread = Thread(
            target=self._heartbeat_loop,
            name=f"simulation-heartbeat-{self.worker_id}",
            daemon=True,
        )
        self._heartbeat_thread.start()
        logger.info("Simulation worker started: %s", self.worker_id)

        try:
            while self.running:
                try:
                    processed = self.process_one()
                    if not processed:
                        self._stop_event.wait(self.poll_interval)
                except Exception:
                    logger.exception("Simulation worker loop error.")
                    self._stop_event.wait(self.poll_interval)
        finally:
            self._stop_event.set()
            if self._heartbeat_thread is not None:
                self._heartbeat_thread.join(
                    timeout=max(1.0, self.lease_seconds / 3)
                )
            db = self.session_factory()
            try:
                worker = db.get(SimulationWorkerRecord, self.worker_id)
                if worker is not None:
                    worker.status = "stopped"
                    worker.current_event_id = None
                    worker.current_processing_started_at = None
                    worker.last_heartbeat_at = datetime.now(timezone.utc)
                    db.commit()
            except Exception:
                db.rollback()
                logger.exception(
                    "Could not mark worker stopped: %s", self.worker_id
                )
            finally:
                db.close()
            logger.info("Simulation worker stopped: %s", self.worker_id)

    def stop(self):
        self.running = False
        self._stop_event.set()
