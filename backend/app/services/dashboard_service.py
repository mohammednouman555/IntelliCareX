from datetime import datetime

from sqlalchemy.orm import Session

from app.services.analytics_service import get_analytics_overview
from app.schemas.dashboard import (
    DashboardSummary,
    DepartmentActivity,
)


def get_dashboard_summary(
    db: Session,
    current_user,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> DashboardSummary:
    if start_at is None and end_at is None:
        analytics = get_analytics_overview(db, current_user)
    else:
        analytics = get_analytics_overview(
            db,
            current_user,
            start_at=start_at,
            end_at=end_at,
        )
    department_activity = []

    for department in analytics.departments:
        capacity = department.capacity
        department_activity.append(
            DepartmentActivity(
                department_id=department.department_id,
                department_name=department.department_name,
                department_code=department.department_code,
                capacity=capacity,
                total_beds=department.total_beds,
                occupied_beds=department.occupied_beds,
                available_beds=department.available_beds,
                utilization_percentage=(
                    round(department.occupied_beds / capacity * 100, 1)
                    if capacity > 0
                    else 0.0
                ),
            )
        )

    return DashboardSummary(
        total_patients=analytics.total_patients,
        total_departments=len(analytics.departments),
        total_staff=sum(item.count for item in analytics.staff_distribution),
        total_beds=analytics.total_beds,
        available_beds=analytics.available_beds,
        occupied_beds=analytics.occupied_beds,
        scheduled_appointments=analytics.scheduled_appointments,
        active_admissions=analytics.active_admissions,
        department_activity=department_activity,
    )