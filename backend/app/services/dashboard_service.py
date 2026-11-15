from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.appointment import Appointment
from app.db.models.bed import Bed
from app.db.models.department import Department
from app.db.models.patient import Patient
from app.db.models.staff import Staff
from app.db.models.admission import Admission
from app.schemas.dashboard import (
    DashboardSummary,
    DepartmentActivity,
)


def get_dashboard_summary(db: Session) -> DashboardSummary:
    total_patients = db.scalar(
        select(func.count(Patient.id))
    ) or 0

    total_departments = db.scalar(
        select(func.count(Department.id))
    ) or 0

    total_staff = db.scalar(
        select(func.count(Staff.id))
    ) or 0

    total_beds = db.scalar(
        select(func.count(Bed.id))
    ) or 0

    available_beds = db.scalar(
        select(func.count(Bed.id)).where(
            Bed.status == "Available"
        )
    ) or 0

    occupied_beds = db.scalar(
        select(func.count(Bed.id)).where(
            Bed.status == "Occupied"
        )
    ) or 0

    scheduled_appointments = db.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.status == "Scheduled"
        )
    ) or 0

    active_admissions = db.scalar(
        select(func.count(Admission.id)).where(
            Admission.status == "Admitted"
        )
    ) or 0

    departments = db.scalars(
        select(Department).order_by(Department.name)
    ).all()

    department_activity = []

    for department in departments:
        department_beds = db.scalar(
            select(func.count(Bed.id)).where(
                Bed.department_id == department.id
            )
        ) or 0

        department_occupied = db.scalar(
            select(func.count(Bed.id)).where(
                Bed.department_id == department.id,
                Bed.status == "Occupied",
            )
        ) or 0

        department_available = max(
            department_beds - department_occupied,
            0,
        )

        capacity = department.capacity or department_beds

        utilization_percentage = (
            round(
                (department_occupied / capacity) * 100,
                1,
            )
            if capacity > 0
            else 0.0
        )

        department_activity.append(
            DepartmentActivity(
                department_id=str(department.id),
                department_name=department.name,
                department_code=department.code,
                capacity=capacity,
                occupied_beds=department_occupied,
                available_beds=department_available,
                utilization_percentage=utilization_percentage,
            )
        )

    return DashboardSummary(
        total_patients=total_patients,
        total_departments=total_departments,
        total_staff=total_staff,
        total_beds=total_beds,
        available_beds=available_beds,
        occupied_beds=occupied_beds,
        scheduled_appointments=scheduled_appointments,
        active_admissions=active_admissions,
        department_activity=department_activity,
    )