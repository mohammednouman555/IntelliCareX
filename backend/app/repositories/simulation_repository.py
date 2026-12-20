
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models.bed import Bed
from app.db.models.department import Department
from app.db.models.simulation import (
    SimulationConfiguration,
    SimulationEventActionRecord,
    SimulationEventRecord,
    SimulationRun,
    SimulationWorkerRecord,
)
from app.db.models.simulation_operations import (
    SimulationAdmissionRecord,
    SimulationAppointmentRecord,
    SimulationBedState,
    SimulationPatientRecord,
    SimulationStaffShiftRecord,
)
from app.schemas.simulation import SimulationStatus


class SimulationRepository:

    def __init__(self, db: Session):
        self.db = db

    def create_configuration(self, data: dict):
        obj = SimulationConfiguration(**data)
        self.db.add(obj)
        self.db.flush()
        return obj

    def get_configuration(
        self,
        config_id: UUID,
        hospital_id: UUID | None = None,
        for_update: bool = True,
    ):
        query = self.db.query(SimulationConfiguration).filter(
            SimulationConfiguration.id == config_id
        )
        if hospital_id is not None:
            query = query.filter(
                SimulationConfiguration.hospital_id == hospital_id
            )
        if for_update:
            query = query.with_for_update()
        return query.first()

    def list_configurations(self, hospital_id: UUID):
        return (
            self.db.query(SimulationConfiguration)
            .filter(
                SimulationConfiguration.hospital_id == hospital_id,
            )
            .order_by(SimulationConfiguration.created_at.desc())
            .all()
        )

    def save_configuration(self, configuration):
        self.db.flush()
        return configuration

    def create_run(self, data: dict):
        obj = SimulationRun(**data)
        self.db.add(obj)
        self.db.flush()
        return obj

    def get_run(
        self,
        run_id: UUID,
        hospital_id: UUID,
        for_update: bool = False,
    ):
        query = self.db.query(SimulationRun).filter(
            SimulationRun.id == run_id,
            SimulationRun.hospital_id == hospital_id,
        )

        if for_update:
            query = query.with_for_update()

        return query.first()

    def list_runs(self, hospital_id: UUID):
        return (
            self.db.query(SimulationRun)
            .filter(SimulationRun.hospital_id == hospital_id)
            .order_by(SimulationRun.created_at.desc())
            .all()
        )

    def list_events(
        self,
        run_id: UUID,
        hospital_id: UUID,
        status: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ):
        query = self.db.query(SimulationEventRecord).filter(
            SimulationEventRecord.run_id == run_id,
            SimulationEventRecord.hospital_id == hospital_id,
        )
        if status:
            query = query.filter(SimulationEventRecord.status == status)
        if event_type:
            query = query.filter(
                SimulationEventRecord.event_type == event_type
            )
        return (
            query.order_by(
                SimulationEventRecord.created_at.desc(),
                SimulationEventRecord.id.desc(),
            )
            .offset(offset)
            .limit(limit)
            .all()
        )

    def list_event_actions(
        self, event_id: UUID, run_id: UUID, hospital_id: UUID
    ):
        return (
            self.db.query(SimulationEventActionRecord)
            .join(
                SimulationEventRecord,
                SimulationEventRecord.id
                == SimulationEventActionRecord.event_id,
            )
            .filter(
                SimulationEventActionRecord.event_id == event_id,
                SimulationEventRecord.run_id == run_id,
                SimulationEventRecord.hospital_id == hospital_id,
            )
            .order_by(
                SimulationEventActionRecord.created_at.asc(),
                SimulationEventActionRecord.id.asc(),
            )
            .all()
        )

    def list_workers(self):
        return (
            self.db.query(SimulationWorkerRecord)
            .order_by(
                SimulationWorkerRecord.last_heartbeat_at.desc(),
                SimulationWorkerRecord.worker_id.asc(),
            )
            .all()
        )

    def cancel_pending_events(self, run_id: UUID, reason: str) -> int:
        return (
            self.db.query(SimulationEventRecord)
            .filter(
                SimulationEventRecord.run_id == run_id,
                SimulationEventRecord.status == "pending",
            )
            .update(
                {
                    SimulationEventRecord.status: "cancelled",
                    SimulationEventRecord.processed_at:
                        datetime.now(timezone.utc),
                    SimulationEventRecord.error_message: reason,
                },
                synchronize_session=False,
            )
        )

    def hospital_overview(self, hospital_id: UUID):
        def count(model, *criteria):
            query = self.db.query(model)
            if criteria:
                query = query.filter(*criteria)
            return query.count()

        runs = self.list_runs(hospital_id)
        run_statuses = [run.status for run in runs]
        run_ids = [run.id for run in runs]
        run_scope = (
            SimulationPatientRecord.run_id.in_(run_ids)
            if run_ids
            else SimulationPatientRecord.run_id.is_(None)
        )
        occupied_by_run = (
            self.db.query(
                SimulationBedState.run_id,
                func.count(SimulationBedState.id),
            )
            .filter(
                SimulationBedState.hospital_id == hospital_id,
                SimulationBedState.status == "Occupied",
            )
            .group_by(SimulationBedState.run_id)
            .all()
        )

        return {
            "hospital_id": hospital_id,
            "configurations": count(
                SimulationConfiguration,
                SimulationConfiguration.hospital_id == hospital_id,
            ),
            "active_runs": sum(
                status == SimulationStatus.RUNNING for status in run_statuses
            ),
            "paused_runs": sum(
                status == SimulationStatus.PAUSED for status in run_statuses
            ),
            "completed_runs": sum(
                status == SimulationStatus.COMPLETED
                for status in run_statuses
            ),
            "stopped_runs": sum(
                status == SimulationStatus.STOPPED for status in run_statuses
            ),
            "failed_runs": sum(
                status == SimulationStatus.FAILED for status in run_statuses
            ),
            "failed_events": count(
                SimulationEventRecord,
                SimulationEventRecord.hospital_id == hospital_id,
                SimulationEventRecord.status == "failed",
            ),
            "patient_arrivals": count(
                SimulationPatientRecord,
                SimulationPatientRecord.hospital_id == hospital_id,
                run_scope,
                SimulationPatientRecord.status == "Waiting",
            ),
            "emergency_arrivals": count(
                SimulationPatientRecord,
                SimulationPatientRecord.hospital_id == hospital_id,
                run_scope,
                SimulationPatientRecord.status == "Emergency Waiting",
            ),
            "appointments": count(
                SimulationAppointmentRecord,
                SimulationAppointmentRecord.hospital_id == hospital_id,
            ),
            "admissions": count(
                SimulationAdmissionRecord,
                SimulationAdmissionRecord.hospital_id == hospital_id,
            ),
            "discharges": count(
                SimulationAdmissionRecord,
                SimulationAdmissionRecord.hospital_id == hospital_id,
                SimulationAdmissionRecord.status == "Discharged",
            ),
            "occupied_simulated_beds": max(
                (occupied_count for _, occupied_count in occupied_by_run),
                default=0,
            ),
            "total_beds": (
                self.db.query(Bed)
                .join(Department, Bed.department_id == Department.id)
                .filter(Department.hospital_id == hospital_id)
                .count()
            ),
            "active_staff_shifts": count(
                SimulationStaffShiftRecord,
                SimulationStaffShiftRecord.hospital_id == hospital_id,
                SimulationStaffShiftRecord.status == "On Duty",
            ),
            "runs": runs,
        }

    def save_run(self, run):
        self.db.flush()
        return run
