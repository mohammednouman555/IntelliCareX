
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.db.models.user import User
from app.db.session import engine, get_db
from app.main import app


client = TestClient(app)

BASELINE = {
    "data_source": "test baseline",
    "historical_days": 30,
    "departments": [
        {
            "department": "Test Emergency",
            "department_id": str(uuid4()),
            "capacity": 20,
            "available_beds": 10,
            "total_beds": 20,
            "active_staff": 5,
            "role_counts": {
                "Doctor": 2,
                "Nurse": 2,
                "Support Staff": 1,
            },
            "historical_patients": 10,
            "historical_appointments": 8,
            "historical_admissions": 3,
            "forecast_demand": 5.0,
            "configuration": {
                "arrival_rate": 0.02,
                "service_minutes": 20,
                "resources": 5,
            },
        }
    ],
    "staff_by_role": {
        "Doctor": 2,
        "Nurse": 2,
        "Support Staff": 1,
    },
    "historical_window_start": "2026-01-01",
}


@pytest.fixture
def api_user():
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )
    previous_override = app.dependency_overrides.get(get_db)

    try:
        database_name = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if database_name != "intellicarex_test":
            pytest.fail(
                f"Safety check failed: connected to "
                f"{database_name!r}, not 'intellicarex_test'."
            )

        def override_get_db():
            yield db

        app.dependency_overrides[get_db] = override_get_db

        user = User(
            id=uuid4(),
            username=f"ai_test_{uuid4().hex[:10]}",
            email=f"{uuid4().hex[:12]}@example.test",
            full_name="AI Module Integration Test",
            password_hash=hash_password("TestPassword@12345"),
            role="Admin",
            hospital_id=None,
            is_active=True,
        )
        db.add(user)
        db.flush()

        token = create_access_token(
            subject=str(user.id),
            role=user.role,
        )

        yield {
            "user": user,
            "headers": {"Authorization": f"Bearer {token}"},
            "db": db,
        }

    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override

        db.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()


@pytest.fixture
def mocked_ai_services(monkeypatch):
    import app.api.v1.endpoints.workforce as workforce_endpoint
    import app.api.v1.endpoints.digital_twin as digital_twin_endpoint
    import app.api.v1.endpoints.scenario_comparison as comparison_endpoint
    import app.api.v1.endpoints.decision_support as decision_endpoint

    monkeypatch.setattr(
        workforce_endpoint,
        "optimize_workforce",
        lambda db, current_user: {
            "data_source": "test",
            "summary": {
                "total_required_staff": 5,
                "total_allocated_staff": 5,
                "total_shortage": 0,
                "optimization_status": "optimal",
            },
            "hospitals": [],
            "excluded_departments": [],
            "allocations": [
                {
                    "department": "Test Emergency",
                    "role": "Doctor",
                    "forecast_demand": 5.0,
                    "required_staff": 2,
                    "available_pool": 2,
                    "allocated_staff": 2,
                    "shortage": 0,
                }
            ],
        },
    )

    monkeypatch.setattr(
        digital_twin_endpoint,
        "load_hospital_baseline",
        lambda db, current_user: BASELINE,
    )

    monkeypatch.setattr(
        digital_twin_endpoint,
        "run_digital_twin",
        lambda baseline: {
            "data_source": "test",
            "simulation_engine": "test-engine",
            "summary": {
                "simulation_duration_hours": 24,
                "total_patients_arrived": 10,
                "total_patients_completed": 8,
                "average_wait_minutes": 5.0,
                "overall_resource_utilization_percentage": 50.0,
            },
            "departments": [
                {
                    "department": "Test Emergency",
                    "patients_arrived": 10,
                    "patients_completed": 8,
                    "average_wait_minutes": 5.0,
                    "average_queue_length": 1.0,
                    "resource_utilization_percentage": 50.0,
                }
            ],
        },
    )

    def fake_scenario(
        baseline,
        demand_change_percentage,
        doctor_change,
        nurse_change,
        simulation_duration_hours,
    ):
        return {
            "data_source": "test",
            "simulation_engine": "test-engine",
            "scenario": {
                "demand_change_percentage": demand_change_percentage,
                "doctor_change": doctor_change,
                "nurse_change": nurse_change,
                "simulation_duration_hours": simulation_duration_hours,
            },
            "summary": {
                "simulation_duration_hours": simulation_duration_hours,
                "total_patients_arrived": 10,
                "total_patients_completed": 8,
                "average_wait_minutes": 5.0,
                "overall_resource_utilization_percentage": 50.0,
            },
            "results": [],
            "departments": [],
            "decision_analysis": {
                "risk_level": "low",
                "risk_score": 0.1,
                "explanation": "Test result",
                "recommendations": [],
                "department_diagnoses": [],
            },
            "workforce_plan": {
                "summary": {
                    "total_required_staff": 2,
                    "total_available_staff": 2,
                    "total_allocated_staff": 2,
                    "total_shortage": 0,
                },
                "allocations": [],
            },
        }

    monkeypatch.setattr(
        digital_twin_endpoint, "run_scenario", fake_scenario
    )
    monkeypatch.setattr(
        comparison_endpoint,
        "load_hospital_baseline",
        lambda db, current_user: BASELINE,
    )
    monkeypatch.setattr(
        comparison_endpoint,
        "compare_scenarios",
        lambda scenarios, baseline: {
            "data_source": "test",
            "scenarios": [
                {
                    "scenario_name": item["name"],
                    "demand_change_percentage": item["demand_change_percentage"],
                    "doctor_change": item["doctor_change"],
                    "nurse_change": item["nurse_change"],
                    "patients_arrived": 10,
                    "patients_completed": 8,
                    "average_wait_minutes": 5.0,
                    "resource_utilization_percentage": 50.0,
                    "staffing_shortage": 0,
                    "risk_level": "low",
                    "risk_score": 0.1,
                }
                for item in scenarios
            ],
            "best_scenario": scenarios[0]["name"],
            "worst_scenario": scenarios[-1]["name"],
        },
    )
    monkeypatch.setattr(
        decision_endpoint,
        "get_decision_support",
        lambda db, current_user: {
            "data_source": "test",
            "overall_status": "healthy",
            "summary": [],
            "recommendations": [],
            "departments": [],
            "explainability_model": "test-model",
            "explainability_method": "test-method",
        },
    )


def test_ai_endpoints_require_authentication():
    requests = [
        ("GET", "/api/v1/workforce/optimize", None),
        ("GET", "/api/v1/digital-twin/simulate", None),
        ("POST", "/api/v1/digital-twin/scenario", {}),
        ("POST", "/api/v1/scenario-comparison/compare", {"scenarios": []}),
        ("GET", "/api/v1/decision-support/overview", None),
    ]

    for method, url, payload in requests:
        response = client.request(
            method,
            url,
            json=payload if method == "POST" else None,
        )
        assert response.status_code in (401, 403), (
            f"{method} {url}: {response.status_code} {response.text}"
        )


def test_doctor_is_forbidden_from_admin_only_ai_endpoints(api_user):
    db = api_user["db"]

    doctor = User(
        id=uuid4(),
        username=f"ai_doctor_{uuid4().hex[:10]}",
        email=f"{uuid4().hex[:12]}@example.test",
        full_name="AI Test Doctor",
        password_hash=hash_password("TestPassword@12345"),
        role="Doctor",
        hospital_id=None,
        is_active=True,
    )

    db.add(doctor)
    db.flush()

    token = create_access_token(
        subject=str(doctor.id),
        role=doctor.role,
    )
    headers = {"Authorization": f"Bearer {token}"}

    restricted_endpoints = [
        ("GET", "/api/v1/workforce/optimize"),
        ("GET", "/api/v1/digital-twin/simulate"),
        (
            "POST",
            "/api/v1/scenario-comparison/compare",
        ),
    ]

    for method, url in restricted_endpoints:
        response = client.request(
            method,
            url,
            headers=headers,
            json={} if method == "POST" else None,
        )

        assert response.status_code == 403, (
            f"{method} {url}: expected 403, "
            f"received {response.status_code}: {response.text}"
        )


def test_doctor_can_access_decision_support(api_user, mocked_ai_services):
    db = api_user["db"]

    doctor = User(
        id=uuid4(),
        username=f"ai_doctor_{uuid4().hex[:10]}",
        email=f"{uuid4().hex[:12]}@example.test",
        full_name="AI Decision Support Doctor",
        password_hash=hash_password("TestPassword@12345"),
        role="Doctor",
        hospital_id=None,
        is_active=True,
    )

    db.add(doctor)
    db.flush()

    token = create_access_token(
        subject=str(doctor.id),
        role=doctor.role,
    )

    response = client.get(
        "/api/v1/decision-support/overview",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text


def test_workforce_response_contract(api_user, mocked_ai_services):
    response = client.get(
        "/api/v1/workforce/optimize",
        headers=api_user["headers"],
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert {
        "data_source", "summary", "allocations",
        "hospitals", "excluded_departments",
    } <= data.keys()
    assert data["hospitals"] == []
    assert data["excluded_departments"] == []
    assert {
        "total_required_staff",
        "total_allocated_staff",
        "total_shortage",
        "optimization_status",
    } <= data["summary"].keys()


def test_digital_twin_response_contract(api_user, mocked_ai_services):
    response = client.get(
        "/api/v1/digital-twin/simulate",
        headers=api_user["headers"],
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert {"data_source", "simulation_engine", "summary", "departments"} <= data.keys()
    assert data["summary"]["simulation_duration_hours"] == 24


def test_digital_twin_scenario_response_contract(api_user, mocked_ai_services):
    payload = {
        "demand_change_percentage": 10,
        "doctor_change": 1,
        "nurse_change": -1,
        "simulation_duration_hours": 24,
    }
    response = client.post(
        "/api/v1/digital-twin/scenario",
        headers=api_user["headers"],
        json=payload,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert {
        "data_source", "simulation_engine", "scenario", "summary",
        "results", "departments", "decision_analysis", "workforce_plan",
    } <= data.keys()
    assert data["scenario"] == payload


@pytest.mark.parametrize(
    "payload",
    [
        {"demand_change_percentage": -51},
        {"demand_change_percentage": 101},
        {"doctor_change": 11},
        {"nurse_change": 21},
        {"simulation_duration_hours": 5},
        {"simulation_duration_hours": 73},
    ],
)
def test_digital_twin_rejects_invalid_scenario_parameters(
    api_user, mocked_ai_services, payload
):
    response = client.post(
        "/api/v1/digital-twin/scenario",
        headers=api_user["headers"],
        json=payload,
    )
    assert response.status_code == 422, response.text


def test_scenario_comparison_response_contract(api_user, mocked_ai_services):
    payload = {
        "scenarios": [
            {
                "name": "baseline",
                "demand_change_percentage": 0,
                "doctor_change": 0,
                "nurse_change": 0,
                "simulation_duration_hours": 24,
            },
            {
                "name": "increased staffing",
                "demand_change_percentage": 10,
                "doctor_change": 1,
                "nurse_change": 1,
                "simulation_duration_hours": 24,
            },
        ]
    }
    response = client.post(
        "/api/v1/scenario-comparison/compare",
        headers=api_user["headers"],
        json=payload,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert {"data_source", "scenarios", "best_scenario", "worst_scenario"} <= data.keys()
    assert len(data["scenarios"]) == 2


def test_scenario_comparison_rejects_missing_scenarios(api_user, mocked_ai_services):
    response = client.post(
        "/api/v1/scenario-comparison/compare",
        headers=api_user["headers"],
        json={},
    )
    assert response.status_code == 422, response.text


def test_decision_support_response_contract(api_user, mocked_ai_services):
    response = client.get(
        "/api/v1/decision-support/overview",
        headers=api_user["headers"],
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert {
        "data_source", "overall_status", "summary", "recommendations",
        "departments", "explainability_model", "explainability_method",
    } <= data.keys()
