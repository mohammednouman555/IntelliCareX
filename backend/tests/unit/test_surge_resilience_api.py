import pytest
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies.auth import get_current_user
from app.api.v1.endpoints.surge_resilience import get_service, router
from app.schemas.surge_resilience import (
    NetworkSurgeAssessmentCreate,
)


def test_create_assessment_route_preserves_response_contract():
    assessment_id = uuid4()

    class FakeService:
        def create_assessment(self, user, request):
            assert user.role == "Admin"
            assert request.idempotency_key == "request-1"
            return {
                "id": assessment_id,
                "created_at": "2026-12-10T00:00:00+00:00",
                "data_as_of": "2026-12-10T00:00:00+00:00",
                "report": {"hospitals": [], "summary": {}},
                "recommendations": [],
            }

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: FakeService()
    app.dependency_overrides[get_current_user] = lambda: type(
        "User", (), {"role": "Admin"}
    )()

    response = TestClient(app).post(
        "/network-resilience/assessments",
        json={"idempotency_key": "request-1"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(assessment_id)
    assert response.json()["recommendations"] == []


def test_create_assessment_route_rejects_invalid_scenario_payload():
    class FakeService:
        def create_assessment(self, user, request):
            raise AssertionError("Invalid request must fail before service use")

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: FakeService()
    app.dependency_overrides[get_current_user] = lambda: type(
        "User", (), {"role": "Admin"}
    )()

    response = TestClient(app).post(
        "/network-resilience/assessments",
        json={
            "idempotency_key": "request-2",
            "scenarios": [
                {
                    "name": "Invalid",
                    "demand_change_percentage": 101,
                    "doctor_change": 0,
                    "nurse_change": 0,
                }
            ],
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize("source", ["model", "combined"])
def test_monitor_route_exposes_typed_recovery_eligibility(source):
    recommendation_id = uuid4()
    received_sources = []

    class FakeService:
        def monitor_recommendation(self, user, requested_id, request):
            assert requested_id == recommendation_id
            received_sources.append(request.source)
            return {
                "recommendation": {"id": recommendation_id},
                "resolution_eligible": False,
                "recovery_eligibility": {
                    "status": "pending",
                    "trigger_source": source,
                    "evidence_source": source,
                    "qualifying_observations": 1,
                    "required_observations": 2,
                    "minimum_interval_seconds": 3600,
                    "next_eligible_at": "2026-12-10T01:00:00+00:00",
                    "reason": "A later observation is required.",
                },
                "decisions": [],
                "recovery_snapshots": [],
            }

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: FakeService()
    app.dependency_overrides[get_current_user] = lambda: type(
        "User", (), {"role": "Admin"}
    )()

    response = TestClient(app).post(
        f"/network-resilience/recommendations/{recommendation_id}/monitor",
        json={"source": source, "idempotency_key": f"monitor-{source}"},
    )

    assert response.status_code == 200
    assert received_sources == [source]
    assert response.json()["recovery_eligibility"][
        "minimum_interval_seconds"
    ] == 3600
