
"""Database-backed operational baseline for AI simulations.

Hospital-owned records are scoped through Department.hospital_id or
Patient.hospital_id. Simulation output remains an estimate, not an actual record.
"""


from datetime import datetime
import os

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.date_window import HISTORICAL_DAYS, get_historical_window

from app.db.models.department import Department
from app.db.models.bed import Bed
from app.db.models.staff import Staff
from app.db.models.patient import Patient
from app.db.models.appointment import Appointment
from app.db.models.admission import Admission
from app.db.models.hospital import Hospital


DEFAULT_SIMULATION_SERVICE_MINUTES = 20


def _simulation_service_minutes() -> int:
    """Read the explicit service-time assumption used by the simulator.

    This is a modelling parameter, not a measured hospital service time.
    Configure it with INTELLICAREX_SIMULATION_SERVICE_MINUTES.
    """
    raw_value = os.getenv(
        "INTELLICAREX_SIMULATION_SERVICE_MINUTES",
        str(DEFAULT_SIMULATION_SERVICE_MINUTES),
    )
    try:
        value = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "INTELLICAREX_SIMULATION_SERVICE_MINUTES must be a positive integer."
        ) from exc
    if value <= 0:
        raise ValueError(
            "INTELLICAREX_SIMULATION_SERVICE_MINUTES must be a positive integer."
        )
    return value


def _scope_department(statement, current_user):
    """Restrict non-global administrators to their assigned hospital."""
    if current_user.role != "Admin":
        if current_user.hospital_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your user account is not assigned to a hospital.",
            )
        statement = statement.where(
            Department.hospital_id == current_user.hospital_id
        )

    return statement


def _patient_department_key(value: str | None) -> str:
    """Normalize stored patient department labels against department names."""
    return (value or "").removesuffix(" - ICX Dev").strip().casefold()


def load_hospital_baseline(
    db: Session,
    current_user,
    historical_days: int = HISTORICAL_DAYS,
    reference_time: datetime | None = None,
) -> dict:
    """Load operational data for the authenticated user's hospital."""

    departments = (
        db.execute(
            _scope_department(
                select(Department).order_by(Department.name),
                current_user,
            )
        )
        .scalars()
        .all()
    )

    if not departments:
        raise HTTPException(
            status_code=422,
            detail="No departments are configured for this hospital.",
        )

    department_ids = [department.id for department in departments]
    active_rows = db.execute(
        select(Admission.patient_id, Admission.bed_id)
        .join(Bed, Admission.bed_id == Bed.id)
        .where(
            Bed.department_id.in_(department_ids),
            func.lower(func.trim(Admission.status)) == "admitted",
            Admission.discharge_time.is_(None),
        )
    ).all()
    active_patient_ids = [row.patient_id for row in active_rows]
    active_bed_ids = [row.bed_id for row in active_rows]

    if len(active_patient_ids) != len(set(active_patient_ids)):
        raise HTTPException(
            status_code=422,
            detail=(
                "Hospital data is inconsistent: a patient has multiple active "
                "admissions. Correct the test dataset before running simulations."
            ),
        )
    if len(active_bed_ids) != len(set(active_bed_ids)):
        raise HTTPException(
            status_code=422,
            detail=(
                "Hospital data is inconsistent: a bed is assigned to multiple "
                "active admissions. Correct the test dataset before running simulations."
            ),
        )

    active_bed_id_set = set(active_bed_ids)
    bed_status_rows = db.execute(
        select(Bed.id, Bed.status).where(
            Bed.department_id.in_(department_ids)
        )
    ).all()
    status_mismatches = [
        row for row in bed_status_rows
        if (str(row.status or "").casefold() == "occupied")
        != (row.id in active_bed_id_set)
    ]
    if status_mismatches:
        raise HTTPException(
            status_code=422,
            detail=(
                "Hospital data is inconsistent: bed statuses do not match "
                "active admissions. Correct the test dataset before running simulations."
            ),
        )

    start, end = get_historical_window(
        days=historical_days,
        end=reference_time,
    )

    department_rows = []
    total_staff_by_role = {
        "Doctor": 0,
        "Nurse": 0,
        "Support Staff": 0,
    }

    for department in departments:
        available_beds = (
            db.scalar(
                select(func.count(Bed.id)).where(
                    Bed.department_id == department.id,
                    func.lower(Bed.status) == "available",
                )
            )
            or 0
        )

        total_beds = (
            db.scalar(
                select(func.count(Bed.id)).where(
                    Bed.department_id == department.id
                )
            )
            or 0
        )

        staff = (
            db.execute(
                select(Staff).where(
                    Staff.department_id == department.id,
                    func.lower(Staff.status) == "active",
                )
            )
            .scalars()
            .all()
        )

        role_counts = {
            "Doctor": 0,
            "Nurse": 0,
            "Support Staff": 0,
        }

        for person in staff:
            role = (person.role or "").lower()

            if any(
                word in role
                for word in ("doctor", "physician", "consultant")
            ):
                role_counts["Doctor"] += 1
            elif "nurse" in role:
                role_counts["Nurse"] += 1
            else:
                role_counts["Support Staff"] += 1

        for role, count in role_counts.items():
            total_staff_by_role[role] += count

        patient_stmt = select(func.count(Patient.id)).where(
            Patient.created_at >= start,
            Patient.created_at < end,
            Patient.department == department.name,
        )

        appointment_stmt = select(
            func.count(Appointment.id)
        ).where(
            Appointment.appointment_time >= start,
            Appointment.appointment_time < end,
            Appointment.department_id == department.id,
        )

        admission_stmt = (
            select(func.count(Admission.id))
            .join(Bed, Admission.bed_id == Bed.id)
            .where(
                Admission.admission_time >= start,
                Admission.admission_time < end,
                Bed.department_id == department.id,
            )
        )

        if current_user.role != "Admin":
            hospital_id = current_user.hospital_id

            patient_stmt = patient_stmt.where(
                Patient.hospital_id == hospital_id
            )

            appointment_stmt = (
                appointment_stmt
                .join(
                    Patient,
                    Appointment.patient_id == Patient.id,
                )
                .where(Patient.hospital_id == hospital_id)
            )

            admission_stmt = (
                admission_stmt
                .join(
                    Patient,
                    Admission.patient_id == Patient.id,
                )
                .where(Patient.hospital_id == hospital_id)
            )

        patient_count = db.scalar(patient_stmt) or 0
        appointment_count = db.scalar(appointment_stmt) or 0
        admission_count = db.scalar(admission_stmt) or 0

        # Use recorded activity as a demand proxy.
        # These counts are not interchangeable clinical measures;
        # retain them separately in the returned baseline.
        event_count = max(
            patient_count,
            appointment_count,
            admission_count,
        )

        arrival_rate = event_count / max(
            historical_days * 24,
            1,
        )

        active_staff = sum(role_counts.values())

        resources = (
            min(active_staff, total_beds)
            if total_beds
            else active_staff
        )

        department_rows.append(
            {
                "department": department.name,
                "department_id": str(department.id),
                "hospital_id": (
                    str(department.hospital_id)
                    if department.hospital_id is not None
                    else None
                ),
                "hospital_name": (
                    db.scalar(
                        select(Hospital.name).where(
                            Hospital.id == department.hospital_id
                        )
                    )
                    if department.hospital_id is not None
                    else None
                ),
                "hospital_city": (
                    db.scalar(
                        select(Hospital.city).where(
                            Hospital.id == department.hospital_id
                        )
                    )
                    if department.hospital_id is not None
                    else None
                ),
                "capacity": int(department.capacity or 0),
                "available_beds": int(available_beds),
                "total_beds": int(total_beds),
                "active_staff": active_staff,
                "role_counts": role_counts,
                "historical_patients": int(patient_count),
                "historical_appointments": int(appointment_count),
                "historical_admissions": int(admission_count),
                "forecast_demand": round(
                    event_count / max(historical_days, 1) * 7,
                    2,
                ),
                "configuration": {
                    "arrival_rate": float(arrival_rate),
                    # Assumption: the database schema does not store
                    # department-specific service-time distributions.
                    "service_minutes": _simulation_service_minutes(),
                    "resources": max(1, int(resources)),
                },
            }
        )

    has_activity = any(
        row["historical_patients"]
        or row["historical_appointments"]
        or row["historical_admissions"]
        for row in department_rows
    )

    if not has_activity:
        raise HTTPException(
            status_code=422,
            detail=(
                "Insufficient historical hospital activity "
                "to run an evidence-based simulation."
            ),
        )

    return {
        "data_source": (
            "Hospital database records; waiting times and "
            "patient flows are simulation estimates"
        ),
        "simulation_assumptions": {
            "service_minutes_per_patient": _simulation_service_minutes(),
            "service_time_basis": "Configurable modelling assumption; not measured clinical data",
            "arrival_rate_basis": "Historical patient registrations, appointments, and admissions are retained separately; the maximum count is used as a conservative non-additive activity proxy",
            "resource_basis": "Active staff count is used as parallel simulation capacity; this is not a role-specific clinical staffing model",
        },
        "historical_days": historical_days,
        "departments": department_rows,
        "staff_by_role": total_staff_by_role,
        "historical_window_start": start.isoformat(),
        "historical_window_end_exclusive": end.isoformat(),
    }
