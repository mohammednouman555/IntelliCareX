
import logging

import numpy as np
import pandas as pd
import shap
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.core.date_window import get_historical_window

from app.db.models.patient import Patient
from app.services.forecasting_service import (
    FEATURE_COLUMNS,
    FORECAST_DAYS,
    _add_features,
    _build_history,
    _create_future_features,
    _get_daily_counts,
    _train_model,
)

logger = logging.getLogger(__name__)

FEATURE_LABELS = {
    "day_of_week": "Day of Week",
    "day_of_month": "Day of Month",
    "month": "Month",
    "trend": "Historical Trend",
}


def _get_impact_label(shap_value: float) -> str:
    if shap_value > 0:
        return "Increases prediction"
    if shap_value < 0:
        return "Decreases prediction"
    return "No contribution"


def _normalise_shap_values(values: object) -> np.ndarray:
    """Normalize SHAP output to a rows-by-features matrix."""
    result = np.asarray(values)

    if result.ndim == 3:
        result = result[:, :, 0]

    if result.ndim != 2:
        raise ValueError(
            f"Unexpected SHAP output shape: {result.shape}"
        )

    return result


def get_demand_explanations(
    db: Session,
    current_user,
    reference_time=None,
) -> dict:
    """Explain patient-registration forecasts from real PostgreSQL records."""
    is_admin = current_user.role == "Admin"
    hospital_id = current_user.hospital_id

    if not is_admin and hospital_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your user account is not assigned to a hospital.",
        )

    start_time, end_time = get_historical_window(end=reference_time)
    start_date = start_time.date()
    end_date = end_time.date()

    daily_counts = _get_daily_counts(
        db=db,
        model=Patient,
        timestamp_column=Patient.created_at,
        start_date=start_time,
        end_date=end_time,
        hospital_id=hospital_id,
        is_admin=is_admin,
    )

    history = _build_history(
        daily_counts,
        start_date,
        end_date,
    )

    history = history.rename(columns={"value": "patients"})
    history["date"] = pd.to_datetime(history["date"])
    history = _add_features(history)

    if len(history) < 14 or history["patients"].sum() < 14:
        raise HTTPException(
            status_code=422,
            detail=(
                "Insufficient real patient-registration history "
                "to generate demand explanations."
            ),
        )

    model = _train_model(history, target_column="patients")
    future = _create_future_features(
        history,
        days=FORECAST_DAYS,
    )
    X_future = future[FEATURE_COLUMNS]

    predictions = model.predict(X_future)

    if not np.isfinite(predictions).all():
        raise HTTPException(
            status_code=422,
            detail="The model returned invalid predictions.",
        )

    explainer = shap.TreeExplainer(model)
    raw_shap_values = explainer.shap_values(X_future)
    shap_values = _normalise_shap_values(raw_shap_values)

    if shap_values.shape != X_future.shape:
        raise ValueError(
            "SHAP feature contributions do not match prediction inputs."
        )

    expected_values = np.asarray(explainer.expected_value).reshape(-1)
    if expected_values.size == 0 or not np.isfinite(expected_values[0]):
        raise ValueError("SHAP returned an invalid baseline value.")

    base_value = float(expected_values[0])
    reconstructed = base_value + shap_values.sum(axis=1)

    if not np.allclose(
        reconstructed,
        predictions,
        rtol=1e-3,
        atol=0.05,
    ):
        logger.warning(
            "SHAP contributions do not reconcile with all predictions."
        )

    forecast_explanations = []

    for index, row in future.iterrows():
        impacts = []

        for feature_index, feature in enumerate(FEATURE_COLUMNS):
            contribution = float(shap_values[index, feature_index])

            impacts.append({
                "feature": FEATURE_LABELS[feature],
                "value": float(row[feature]),
                "shap_value": round(contribution, 4),
                "impact": _get_impact_label(contribution),
            })

        impacts.sort(
            key=lambda item: abs(item["shap_value"]),
            reverse=True,
        )

        forecast_explanations.append({
            "date": pd.Timestamp(row["date"]).date().isoformat(),
            "prediction": round(
                max(0.0, float(predictions[index])),
                2,
            ),
            "base_value": round(base_value, 2),
            "top_factors": impacts,
        })

    mean_abs_shap = np.mean(np.abs(shap_values), axis=0)

    global_importance = [
        {
            "feature": FEATURE_LABELS[feature],
            "value": round(float(mean_abs_shap[index]), 4),
            "shap_value": round(float(mean_abs_shap[index]), 4),
            "impact": "Global importance",
        }
        for index, feature in enumerate(FEATURE_COLUMNS)
    ]

    global_importance.sort(
        key=lambda item: item["value"],
        reverse=True,
    )

    return {
        "data_source": "PostgreSQL patient-registration records",
        "summary": {
            "model": "Random Forest Regressor",
            "target": "Daily patient registrations",
            "explanation_method": "SHAP TreeExplainer",
            "feature_importance": global_importance,
        },
        "forecast_explanations": forecast_explanations,
    }
