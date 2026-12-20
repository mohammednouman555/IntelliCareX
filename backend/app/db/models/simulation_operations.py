from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class SimulationPatientRecord(Base):
    __tablename__ = "simulation_patients"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("hospitals.id"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("departments.id"), nullable=True
    )
    source_event_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, unique=True
    )
    patient_code: Mapped[str] = mapped_column(String(80), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    date_of_birth: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    gender: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Waiting"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("run_id", "patient_code", name="uq_sim_patient_run_code"),
        Index("ix_sim_patients_run_department", "run_id", "department_id"),
    )


class SimulationAppointmentRecord(Base):
    __tablename__ = "simulation_appointments"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("hospitals.id"), nullable=False
    )
    patient_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("simulation_patients.id", ondelete="CASCADE"),
        nullable=False,
    )
    doctor_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("staff.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("departments.id"), nullable=False
    )
    source_event_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, unique=True
    )
    appointment_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    appointment_type: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Consultation"
    )
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Scheduled"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_sim_appointments_run_time", "run_id", "appointment_time"),
    )


class SimulationBedState(Base):
    __tablename__ = "simulation_bed_states"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    hospital_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("hospitals.id"), nullable=False
    )
    patient_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("simulation_patients.id"),
        nullable=True,
    )
    bed_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("beds.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Available"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("run_id", "bed_id", name="uq_sim_bed_run_bed"),
        Index("ix_sim_bed_states_run_status", "run_id", "status"),
    )


class SimulationAdmissionRecord(Base):
    __tablename__ = "simulation_admissions"


    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("hospitals.id"), nullable=False
    )
    patient_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("simulation_patients.id"),
        nullable=False,
    )
    bed_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("beds.id"), nullable=False
    )
    source_event_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, unique=True
    )
    admission_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    discharge_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Admitted"
    )
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    __table_args__ = (
        Index("ix_sim_admissions_run_status", "run_id", "status"),
    )


class SimulationStaffShiftRecord(Base):
    __tablename__ = "simulation_staff_shifts"


    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("hospitals.id"), nullable=False
    )
    staff_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("staff.id"), nullable=False
    )
    source_event_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, unique=True
    )
    shift_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    shift_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="On Duty"
    )
