
import pytest

from app.services.decision_support_service import (
    _risk_level,
    _build_recommendations,
    get_decision_support,
)


@pytest.mark.parametrize(
    "shortage,wait,utilization,expected",
    [
        (0, 0, 0, "Low"),
        (1, 0, 0, "Medium"),
        (0, 5, 0, "Medium"),
        (0, 0, 60, "Medium"),
        (3, 0, 0, "High"),
        (0, 15, 0, "High"),
        (0, 0, 80, "High"),
    ],
)
def test_risk_level_thresholds(
    shortage, wait, utilization, expected
):
    assert _risk_level(shortage, wait, utilization) == expected


def make_workforce(shortage=0):
    return {
        "summary": {"total_shortage": shortage},
        "allocations": [
            {"department": "Emergency", "shortage": shortage},
            {"department": "Outpatient", "shortage": 0},
        ],
    }


def make_twin(wait=0, utilization=0):
    return {
        "summary": {
            "average_wait_minutes": wait,
            "overall_resource_utilization_percentage": utilization,
        },
        "departments": [
            {
                "department": "Emergency",
                "average_wait_minutes": wait,
                "resource_utilization_percentage": utilization,
            },
            {
                "department": "Outpatient",
                "average_wait_minutes": 0,
                "resource_utilization_percentage": 0,
            },
        ],
    }


def test_recommendations_address_staffing_shortage():
    recommendations = _build_recommendations(
        make_workforce(shortage=4),
        make_twin(),
        [
            {
                "department": "Emergency",
                "average_wait_minutes": 0,
                "resource_utilization_percentage": 0,
            },
            {
                "department": "Outpatient",
                "average_wait_minutes": 0,
                "resource_utilization_percentage": 0,
            },
        ],
    )

    staffing = next(
        item for item in recommendations
        if item["title"] == "Address staffing shortage"
    )

    assert staffing["priority"] == "High"
    assert staffing["department"] == "Emergency"


def test_recommendations_flag_waiting_and_utilization():
    recommendations = _build_recommendations(
        make_workforce(),
        make_twin(),
        [
            {
                "department": "Emergency",
                "average_wait_minutes": 12,
                "resource_utilization_percentage": 75,
            },
            {
                "department": "Outpatient",
                "average_wait_minutes": 2,
                "resource_utilization_percentage": 30,
            },
        ],
    )

    titles = {item["title"] for item in recommendations}

    assert "Reduce patient waiting time" in titles
    assert "Monitor resource utilization" in titles


def test_integrated_decision_support_response(monkeypatch):
    import app.services.decision_support_service as service

    from datetime import datetime, timezone
    reference = datetime(2026, 11, 11, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(
        service,
        "get_historical_window",
        lambda: (reference, reference),
    )
    monkeypatch.setattr(
        service,
        "get_demand_forecast",
        lambda db, current_user, reference_time=None: {
            "total_forecast_patients": 120,
            "historical_data": [
                {"date": "2026-11-11", "actual": 10, "forecast": None}
            ],
            "forecast_data": [
                {"date": "2026-11-12", "actual": None, "forecast": 11}
            ],
            "department_forecasts": [
                {"department": "Emergency", "forecast": 80},
                {"department": "Outpatient", "forecast": 40},
            ],
        },
    )
    monkeypatch.setattr(
        service,
        "optimize_workforce",
        lambda db, current_user, reference_time=None: {
            "summary": {"total_shortage": 2},
            "allocations": [
                {"department": "Emergency", "shortage": 2},
                {"department": "Outpatient", "shortage": 0},
            ],
        },
    )
    monkeypatch.setattr(
        service,
        "load_hospital_baseline",
        lambda db, current_user, reference_time=None: {},
    )
    monkeypatch.setattr(
        service,
        "run_digital_twin",
        lambda baseline: {
            "summary": {
                "average_wait_minutes": 6,
                "overall_resource_utilization_percentage": 65,
            },
            "departments": [
                {
                    "department": "Emergency",
                    "average_wait_minutes": 10,
                    "resource_utilization_percentage": 75,
                },
                {
                    "department": "Outpatient",
                    "average_wait_minutes": 2,
                    "resource_utilization_percentage": 30,
                },
            ],
        },
    )
    monkeypatch.setattr(
        service,
        "get_demand_explanations",
        lambda db, current_user, reference_time=None: {
            "summary": {
                "model": "TestModel",
                "explanation_method": "SHAP",
                "feature_importance": [
                    {
                        "feature": "day of week",
                        "value": 0.4,
                        "shap_value": 0.4,
                        "impact": "Global importance",
                    }
                ],
            },
            "forecast_explanations": [
                {
                    "date": "2026-11-12",
                    "prediction": 10,
                    "base_value": 8,
                    "top_factors": [
                        {
                            "feature": "day of week",
                            "value": 3,
                            "shap_value": 2,
                            "impact": "Increases prediction",
                        }
                    ],
                }
            ],
        },
    )

    result = get_decision_support(
        db=object(),
        current_user=object()
    )

    assert result["overall_status"] == "Stable"
    assert len(result["departments"]) == 2
    assert result["departments"][0]["risk_level"] == "Medium"
    assert result["explainability_model"] == "TestModel"
    assert result["explainability_method"] == "SHAP"
    assert result["explainability_feature_importance"][0]["feature"] == (
        "day of week"
    )
    assert result["explainability_forecast_explanations"][0][
        "top_factors"
    ][0]["shap_value"] == 2
    assert result["patient_registration_history"][0]["actual"] == 10
    assert result["patient_registration_forecast"][0]["forecast"] == 11
    assert result["data_source"]
    assert result["recommendations"]
