import random
from datetime import timedelta, timezone
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models.department import Department
from app.db.models.simulation import (
    SimulationEventRecord,
    SimulationRun,
)
from app.db.models.simulation_operations import SimulationPatientRecord
from app.db.models.staff import Staff
from app.schemas.simulation import (
    SimulationSettings,
    SimulationStatus,
)
from app.services.simulation_event_queue import enqueue_simulation_event


class SimulationWorkloadGenerator:
    MAX_EVENTS_PER_PASS = 100

    def generate_one(self, db: Session) -> bool:
        run = (
            db.query(SimulationRun)
            .filter(SimulationRun.status == SimulationStatus.RUNNING)
            .order_by(
                SimulationRun.workload_cursor_at.asc().nullsfirst()
            )
            .with_for_update(skip_locked=True)
            .first()
        )
        if run is None:
            db.rollback()
            return False

        self.generate_for_run(db, run)
        db.commit()
        return True

    def generate_for_run(self, db: Session, run: SimulationRun) -> int:
        if run.status != SimulationStatus.RUNNING:
            return 0

        settings = SimulationSettings.model_validate(
            run.settings_snapshot or {}
        )
        workload = settings.workload
        if not workload.enabled:
            return 0

        start = run.started_at or run.simulated_time
        if start is None:
            return 0
        if start.tzinfo is None or start.utcoffset() is None:
            start = start.replace(tzinfo=timezone.utc)

        if not run.workload_shifts_seeded:
            self._seed_staff_shifts(db, run, start, workload)
            run.workload_shifts_seeded = True

        if run.workload_cursor_at is None:
            run.workload_cursor_at = start
            run.workload_sequence = 0

        current_time = run.simulated_time or start
        if current_time.tzinfo is None or current_time.utcoffset() is None:
            current_time = current_time.replace(tzinfo=timezone.utc)
        horizon = current_time + timedelta(
            minutes=workload.generation_horizon_minutes
        )
        completion_time = start + timedelta(minutes=run.duration_minutes)
        horizon = min(horizon, completion_time)

        departments = (
            db.query(Department)
            .filter(
                Department.hospital_id == run.hospital_id,
                Department.capacity > 0,
            )
            .order_by(Department.id.asc())
            .all()
        )
        if not departments:
            return 0

        active_counts = dict(
            db.query(
                SimulationPatientRecord.department_id,
                func.count(SimulationPatientRecord.id),
            )
            .filter(
                SimulationPatientRecord.run_id == run.id,
                SimulationPatientRecord.status != "Discharged",
            )
            .group_by(SimulationPatientRecord.department_id)
            .all()
        )
        pending_counts = self._pending_arrival_counts(db, run)

        generated = 0
        interval = timedelta(
            minutes=workload.arrival_interval_minutes
        )

        while (
            run.workload_cursor_at <= horizon
            and run.workload_cursor_at < completion_time
            and generated < self.MAX_EVENTS_PER_PASS
        ):
            available_departments = [
                department
                for department in departments
                if (
                    active_counts.get(department.id, 0)
                    + pending_counts.get(department.id, 0)
                    < department.capacity
                )
            ]
            if not available_departments:
                break

            sequence = run.workload_sequence
            rng = random.Random(
                settings.random_seed + sequence
                if settings.random_seed is not None
                else None
            )
            department = rng.choice(available_departments)
            emergency = rng.random() < workload.emergency_probability
            appointment = rng.random() < workload.appointment_probability
            admission = rng.random() < workload.admission_probability

            event_type = (
                "emergency_arrival" if emergency else "patient_arrival"
            )
            event = enqueue_simulation_event(
                db=db,
                run=run,
                event_type=event_type,
                idempotency_key=(
                    f"workload:{run.id}:{sequence}:arrival"
                ),
                scheduled_at=run.workload_cursor_at,
                payload={
                    "full_name": f"Simulated Patient {sequence + 1}",
                    "patient_code": (
                        f"SIM-{str(run.id)[:8]}-{sequence:06d}"
                    ),
                    "department_id": str(department.id),
                    "_simulation_workload": {
                        "appointment": appointment,
                        "admission": admission,
                        "appointment_lead_minutes":
                            workload.appointment_lead_minutes,
                        "average_stay_minutes":
                            workload.average_stay_minutes,
                    },
                },
            )
            if event is None:
                break

            pending_counts[department.id] = (
                pending_counts.get(department.id, 0) + 1
            )
            run.workload_cursor_at += interval
            run.workload_sequence += 1
            generated += 1

        return generated

    def _pending_arrival_counts(self, db: Session, run: SimulationRun):
        counts: dict = {}
        events = (
            db.query(SimulationEventRecord)
            .filter(
                SimulationEventRecord.run_id == run.id,
                SimulationEventRecord.status.in_(("pending", "processing")),
                SimulationEventRecord.event_type.in_(
                    ("patient_arrival", "emergency_arrival")
                ),
            )
            .all()
        )
        for event in events:
            department_id = (event.payload or {}).get("department_id")
            if department_id is not None:
                department_id = UUID(str(department_id))
                counts[department_id] = counts.get(department_id, 0) + 1
        return counts

    def _seed_staff_shifts(self, db, run, start, workload):
        staff_members = (
            db.query(Staff)
            .join(Department, Staff.department_id == Department.id)
            .filter(
                Department.hospital_id == run.hospital_id,
                Staff.status == "Active",
            )
            .order_by(Staff.id.asc())
            .all()
        )
        for staff in staff_members:
            enqueue_simulation_event(
                db=db,
                run=run,
                event_type="staff_shift_start",
                idempotency_key=(
                    f"workload:{run.id}:staff:{staff.id}:shift:0"
                ),
                scheduled_at=start,
                payload={
                    "staff_id": str(staff.id),
                    "shift_start": start.isoformat(),
                    "_simulation_workload": {
                        "shift_duration_minutes":
                            workload.shift_duration_minutes,
                        "shift_rest_minutes": workload.shift_rest_minutes,
                    },
                },
            )
