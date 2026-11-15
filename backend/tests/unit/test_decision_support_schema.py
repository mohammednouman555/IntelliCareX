from app.schemas.decision_support import DecisionSupportResponse


def test_decision_support_response_exposes_forecast_period_and_allocation():
    payload = {
        "data_source": "PostgreSQL hospital records",
        "overall_status": "Stable",
        "summary": [],
        "recommendations": [],
        "departments": [],
        "forecast_horizon_days": 7,
        "forecast_period_start": "2026-11-14",
        "forecast_period_end": "2026-11-20",
        "unassigned_forecast_patients": 12.5,
        "forecast_allocation_method": "Historical department registration share",
        "explainability_model": "Random Forest",
        "explainability_method": "SHAP",
    }

    response = DecisionSupportResponse.model_validate(payload)

    assert response.forecast_horizon_days == 7
    assert response.forecast_period_start == "2026-11-14"
    assert response.forecast_period_end == "2026-11-20"
    assert response.unassigned_forecast_patients == 12.5
    assert response.forecast_allocation_method == (
        "Historical department registration share"
    )
