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
        "explainability_feature_importance": [
            {
                "feature": "day of week",
                "value": 0.4,
                "shap_value": 0.4,
                "impact": "Global importance",
            }
        ],
        "explainability_forecast_explanations": [
            {
                "date": "2026-11-15",
                "prediction": 12,
                "base_value": 9,
                "top_factors": [
                    {
                        "feature": "day of week",
                        "value": 1,
                        "shap_value": 3,
                        "impact": "Increases prediction",
                    }
                ],
            }
        ],
        "patient_registration_history": [
            {"date": "2026-11-14", "actual": 11, "forecast": None}
        ],
        "patient_registration_forecast": [
            {"date": "2026-11-21", "actual": None, "forecast": 13}
        ],
    }

    response = DecisionSupportResponse.model_validate(payload)

    assert response.forecast_horizon_days == 7
    assert response.forecast_period_start == "2026-11-14"
    assert response.forecast_period_end == "2026-11-20"
    assert response.unassigned_forecast_patients == 12.5
    assert response.forecast_allocation_method == (
        "Historical department registration share"
    )
    assert response.explainability_feature_importance[0].feature == (
        "day of week"
    )
    assert response.explainability_forecast_explanations[0].top_factors[
        0
    ].shap_value == 3
    assert response.patient_registration_history[0].actual == 11
    assert response.patient_registration_forecast[0].forecast == 13
