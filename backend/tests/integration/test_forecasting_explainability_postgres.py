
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


@pytest.fixture
def api_admin():
    """Create a temporary Admin and roll back all database changes."""
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        database_name = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if database_name != "intellicarex_test":
            pytest.fail(
                f"Safety check failed: connected to {database_name!r}, "
                "not 'intellicarex_test'."
            )

        def override_get_db():
            yield db

        app.dependency_overrides[get_db] = override_get_db

        user = User(
            id=uuid4(),
            username=f"forecast_test_{uuid4().hex[:10]}",
            email=f"{uuid4().hex[:12]}@example.test",
            full_name="Temporary Forecast Test Admin",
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
        }

    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()



def test_demand_forecast_uses_postgres_history(api_admin):
    response = client.get(
        "/api/v1/forecasting/demand",
        headers=api_admin["headers"],
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["data_source"] == (
        "PostgreSQL historical hospital records"
    )
    assert data["forecast_horizon_days"] == 7

    assert len(data["historical_data"]) == 100

    # Every metric must report its own availability.
    expected_metrics = {
        "patients",
        "appointments",
        "admissions",
    }

    assert set(data["metric_status"].keys()) == expected_metrics

    for metric in expected_metrics:
        status = data["metric_status"][metric]["status"]
        total = data[f"total_forecast_{metric}"]

        assert status in {"available", "insufficient_history"}

        if status == "available":
            assert total is not None
            assert total >= 0
        else:
            assert total is None
            assert data["metric_status"][metric]["message"]

    # The patient chart is independently controlled by patient
    # forecast availability.
    if data["metric_status"]["patients"]["status"] == "available":
        assert len(data["forecast_data"]) == 7

        for point in data["forecast_data"]:
            assert point["date"]
            assert point["forecast"] is not None
            assert point["forecast"] >= 0
    else:
        assert data["forecast_data"] == []

    for point in data["historical_data"]:
        assert point["date"]
        assert point["actual"] is not None


def test_demand_explainability_returns_shap_results(api_admin):
    response = client.get(
        "/api/v1/explainability/demand",
        headers=api_admin["headers"],
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["data_source"] == (
        "PostgreSQL patient-registration records"
    )
    assert data["summary"]["model"] == "Random Forest Regressor"
    assert data["summary"]["explanation_method"] == "SHAP TreeExplainer"
    assert data["summary"]["feature_importance"]

    for feature in data["summary"]["feature_importance"]:
        assert feature["feature"]
        assert isinstance(feature["shap_value"], (int, float))

    for explanation in data["forecast_explanations"]:
        assert explanation["date"]
        assert isinstance(explanation["prediction"], (int, float))
        assert isinstance(explanation["base_value"], (int, float))
        assert explanation["top_factors"]
