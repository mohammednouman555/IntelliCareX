"""Hospital-scoped analytics aggregation."""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.admission import Admission
from app.db.models.appointment import Appointment
from app.db.models.bed import Bed
from app.db.models.department import Department
from app.db.models.patient import Patient
from app.db.models.staff import Staff
from app.schemas.analytics import (
    AnalyticsOverview,
    DepartmentAnalytics,
    StaffDistribution,
)


def _count(db: Session, statement) -> int:
    result = db.scalar(statement)
    return max(int(result or 0), 0)


def _percentage(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100, 1)


def _hospital_id(current_user):
    if current_user.role == "Admin":
        return None
    if current_user.hospital_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your user account is not assigned to a hospital.",
        )
    return current_user.hospital_id


def get_analytics_overview(db: Session, current_user) -> AnalyticsOverview:
    """Return global totals for Admin, otherwise only the user's hospital."""
    hospital_id = _hospital_id(current_user)
    scoped = hospital_id is not None

    patient_filter = Patient.hospital_id == hospital_id if scoped else True
    appointment_stmt = select(func.count(Appointment.id))
    if scoped:
        appointment_stmt = appointment_stmt.join(
            Patient, Appointment.patient_id == Patient.id
        ).where(Patient.hospital_id == hospital_id)

    admission_stmt = select(func.count(Admission.id))
    if scoped:
        admission_stmt = admission_stmt.join(
            Patient, Admission.patient_id == Patient.id
        ).where(Patient.hospital_id == hospital_id)

    bed_stmt = select(func.count(Bed.id))
    if scoped:
        bed_stmt = bed_stmt.join(
            Department, Bed.department_id == Department.id
        ).where(Department.hospital_id == hospital_id)

    department_stmt = select(Department).order_by(Department.name)
    if scoped:
        department_stmt = department_stmt.where(Department.hospital_id == hospital_id)

    staff_stmt = select(Staff.role, func.count(Staff.id))
    if scoped:
        staff_stmt = staff_stmt.join(
            Department, Staff.department_id == Department.id
        ).where(Department.hospital_id == hospital_id)
    staff_stmt = staff_stmt.group_by(Staff.role).order_by(Staff.role)

    total_patients = _count(
        db, select(func.count(Patient.id)).where(patient_filter)
    )
    total_appointments = _count(db, appointment_stmt)

    def appointment_count(status_value: str) -> int:
        stmt = select(func.count(Appointment.id)).where(
            func.lower(func.trim(Appointment.status)) == status_value.casefold()
        )
        if scoped:
            stmt = stmt.join(
                Patient, Appointment.patient_id == Patient.id
            ).where(Patient.hospital_id == hospital_id)
        return _count(db, stmt)

    total_admissions = _count(db, admission_stmt)

    def admission_count(status_value: str) -> int:
        stmt = select(func.count(Admission.id)).where(
            func.lower(func.trim(Admission.status)) == status_value.casefold()
        )
        if scoped:
            stmt = stmt.join(
                Patient, Admission.patient_id == Patient.id
            ).where(Patient.hospital_id == hospital_id)
        return _count(db, stmt)

    total_beds = _count(db, bed_stmt)

    def bed_count(status_value: str) -> int:
        stmt = select(func.count(Bed.id)).where(
            func.lower(func.trim(Bed.status)) == status_value.casefold()
        )
        if scoped:
            stmt = stmt.join(
                Department, Bed.department_id == Department.id
            ).where(Department.hospital_id == hospital_id)
        return _count(db, stmt)

    available_beds = bed_count("available")
    occupied_beds = bed_count("occupied")

    departments = db.scalars(department_stmt).all()
    department_analytics = []
    for department in departments:
        total_department_beds = _count(
            db, select(func.count(Bed.id)).where(Bed.department_id == department.id)
        )
        occupied_department_beds = _count(
            db, select(func.count(Bed.id)).where(
                Bed.department_id == department.id,
                func.lower(func.trim(Bed.status)) == "occupied",
            )
        )
        available_department_beds = _count(
            db, select(func.count(Bed.id)).where(
                Bed.department_id == department.id,
                func.lower(func.trim(Bed.status)) == "available",
            )
        )
        department_analytics.append(
            DepartmentAnalytics(
                department_id=str(department.id),
                department_name=department.name,
                department_code=department.code,
                capacity=max(int(department.capacity or 0), 0),
                total_beds=total_department_beds,
                occupied_beds=occupied_department_beds,
                available_beds=available_department_beds,
                utilization_percentage=_percentage(
                    occupied_department_beds, total_department_beds
                ),
            )
        )

    staff_rows = db.execute(staff_stmt).all()
    staff_distribution = [
        StaffDistribution(role=role or "Unspecified", count=int(count or 0))
        for role, count in staff_rows
    ]

    return AnalyticsOverview(
        total_patients=total_patients,
        total_appointments=total_appointments,
        scheduled_appointments=appointment_count("scheduled"),
        completed_appointments=appointment_count("completed"),
        cancelled_appointments=appointment_count("cancelled"),
        total_admissions=total_admissions,
        active_admissions=admission_count("admitted"),
        discharged_admissions=admission_count("discharged"),
        total_beds=total_beds,
        available_beds=available_beds,
        occupied_beds=occupied_beds,
        overall_bed_utilization_percentage=_percentage(occupied_beds, total_beds),
        departments=department_analytics,
        staff_distribution=staff_distribution,
    )
