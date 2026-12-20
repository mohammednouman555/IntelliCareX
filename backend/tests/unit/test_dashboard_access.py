from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints.dashboard import dashboard_summary, router
from app.db.session import get_db
from app.schemas.analytics import (
    AnalyticsOverview,
    DepartmentAnalytics,
    StaffDistribution,
)
from app.services import dashboard_service


def test_dashboard_passes_date_window_to_service(monkeypatch):
    start_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    end_at = datetime(2026, 12, 2, tzinfo=timezone.utc)
    user = SimpleNamespace(role="HospitalAdmin", hospital_id="hospital-1")
    received = {}
    expected = object()

    def get_summary(db, current_user, **date_range):
        received.update(
            db=db,
            current_user=current_user,
            **date_range,
        )
        return expected

    monkeypatch.setattr(
        "app.api.v1.endpoints.dashboard.get_dashboard_summary",
        get_summary,
    )

    result = dashboard_summary(
        start_at=start_at,
        end_at=end_at,
        db="database-session",
        current_user=user,
    )

    assert result is expected
    assert received == {
        "db": "database-session",
        "current_user": user,
        "start_at": start_at,
        "end_at": end_at,
    }


def test_dashboard_requires_authentication_without_database_access():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: object()

    response = TestClient(app).get("/dashboard/summary")

    assert response.status_code == 401


def test_dashboard_reuses_scoped_analytics_for_dashboard_contract(
    monkeypatch,
):
    user = SimpleNamespace(role="HospitalAdmin", hospital_id="hospital-1")
    overview = AnalyticsOverview(
        total_patients=4,
        total_appointments=3,
        scheduled_appointments=2,
        completed_appointments=1,
        cancelled_appointments=0,
        total_admissions=2,
        active_admissions=1,
        discharged_admissions=1,
        total_beds=10,
        available_beds=6,
        occupied_beds=3,
        overall_bed_utilization_percentage=30,
        departments=[
            DepartmentAnalytics(
                department_id="department-1",
                department_name="Emergency",
                department_code="ER",
                capacity=8,
                total_beds=10,
                occupied_beds=3,
                available_beds=6,
                utilization_percentage=30,
            )
        ],
        staff_distribution=[
            StaffDistribution(role="Doctor", count=2),
            StaffDistribution(role="Nurse", count=4),
        ],
    )
    received = {}

    def get_scoped_analytics(_db, current_user):
        received["user"] = current_user
        return overview

    monkeypatch.setattr(
        dashboard_service,
        "get_analytics_overview",
        get_scoped_analytics,
    )

    result = dashboard_service.get_dashboard_summary(object(), user)

    assert received["user"] is user
    assert result.total_patients == 4
    assert result.total_staff == 6
    assert result.department_activity[0].capacity == 8
    assert result.department_activity[0].total_beds == 10
    assert result.department_activity[0].utilization_percentage == 37.5


def test_dashboard_does_not_substitute_registered_beds_for_zero_capacity(
    monkeypatch,
):
    user = SimpleNamespace(role="HospitalAdmin", hospital_id="hospital-1")
    overview = AnalyticsOverview(
        total_patients=0,
        total_appointments=0,
        scheduled_appointments=0,
        completed_appointments=0,
        cancelled_appointments=0,
        total_admissions=0,
        active_admissions=0,
        discharged_admissions=0,
        total_beds=4,
        available_beds=4,
        occupied_beds=0,
        overall_bed_utilization_percentage=0,
        departments=[
            DepartmentAnalytics(
                department_id="department-1",
                department_name="Emergency",
                department_code="ER",
                capacity=0,
                total_beds=4,
                occupied_beds=0,
                available_beds=4,
                utilization_percentage=0,
            )
        ],
        staff_distribution=[],
    )
    monkeypatch.setattr(
        dashboard_service,
        "get_analytics_overview",
        lambda _db, _user: overview,
    )

    result = dashboard_service.get_dashboard_summary(object(), user)

    assert result.department_activity[0].capacity == 0
    assert result.department_activity[0].total_beds == 4
    assert result.department_activity[0].utilization_percentage == 0
