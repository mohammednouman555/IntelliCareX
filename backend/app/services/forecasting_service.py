
from datetime import datetime, timedelta
import logging

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.date_window import HISTORICAL_DAYS, get_historical_window

from app.db.models.patient import Patient
from app.db.models.appointment import Appointment
from app.db.models.admission import Admission
from app.db.models.bed import Bed
from app.db.models.department import Department

logger = logging.getLogger(__name__)

FORECAST_DAYS = 7


class InsufficientForecastHistoryError(Exception):
    """Raised when a metric lacks sufficient real historical activity."""

FEATURE_COLUMNS = [
    "day_of_week",
    "day_of_month",
    "month",
    "trend",
]

def _add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Apply the same feature transformation to training and prediction data."""
    result = df.copy()
    result["date"] = pd.to_datetime(result["date"])
    result["day_of_week"] = result["date"].dt.dayofweek
    result["day_of_month"] = result["date"].dt.day
    result["month"] = result["date"].dt.month
    result["trend"] = np.arange(len(result))
    return result


def _train_model(
    history: pd.DataFrame,
    target_column: str = "patients",
) -> RandomForestRegressor:
    """Train the deterministic model used by forecasting and explainability."""
    if target_column not in history.columns:
        raise ValueError(f"Missing forecasting target: {target_column}")

    training = _add_features(history)
    training = training.dropna(subset=FEATURE_COLUMNS + [target_column])

    if len(training) < 14:
        raise ValueError(
            "At least 14 valid historical observations are required."
        )

    if not np.isfinite(training[FEATURE_COLUMNS].to_numpy(dtype=float)).all():
        raise ValueError("Forecast features contain invalid numeric values.")

    if not np.isfinite(training[target_column].to_numpy(dtype=float)).all():
        raise ValueError("Forecast target contains invalid numeric values.")

    model = RandomForestRegressor(
        n_estimators=200,
        random_state=42,
        max_depth=8,
        min_samples_leaf=2,
        n_jobs=1,
    )
    model.fit(training[FEATURE_COLUMNS], training[target_column])
    return model


def _create_future_features(
    history: pd.DataFrame,
    days: int = FORECAST_DAYS,
) -> pd.DataFrame:
    """Build future feature rows using the training trend convention."""
    if days < 1:
        raise ValueError("Forecast days must be at least one.")

    if history.empty or "date" not in history.columns:
        raise ValueError("Historical data is required to create future dates.")

    dates = pd.to_datetime(history["date"])
    if dates.isna().any():
        raise ValueError("Historical dates contain invalid values.")

    last_date = dates.max()
    future_dates = pd.date_range(
        start=last_date + pd.Timedelta(days=1),
        periods=days,
        freq="D",
    )

    future = pd.DataFrame({"date": future_dates})
    future["day_of_week"] = future["date"].dt.dayofweek
    future["day_of_month"] = future["date"].dt.day
    future["month"] = future["date"].dt.month

    # Match the trend index used when _add_features processes the history.
    future["trend"] = np.arange(len(history), len(history) + days)

    return future



def _evaluate_holdout(
    history: pd.DataFrame,
    target_column: str = "patients",
    holdout_days: int = 7,
) -> dict:
    """Compare Random Forest with a weekly seasonal-naive baseline.

    The holdout rows are never used to train the model or construct
    the baseline. Results are diagnostic, not proof of real-world accuracy.
    """
    if holdout_days < 1 or len(history) <= holdout_days:
        return {
            "status": "insufficient_data",
            "holdout_days": 0,
            "mae": None,
            "rmse": None,
            "baseline_mae": None,
            "baseline_rmse": None,
            "better_model": None,
        }
    if target_column not in history.columns:
        return {
            "status": "evaluation_failed",
            "holdout_days": 0,
            "mae": None,
            "rmse": None,
            "baseline_mae": None,
            "baseline_rmse": None,
            "better_model": None,
        }

    training_history = history.iloc[:-holdout_days].copy()
    holdout_history = history.iloc[-holdout_days:].copy()

    try:
        actual = pd.to_numeric(
            holdout_history[target_column],
            errors="coerce",
        ).to_numpy(dtype=float)

        training_values = pd.to_numeric(
            training_history[target_column],
            errors="coerce",
        ).to_numpy(dtype=float)

        if (
            len(training_values) < 7
            or not np.isfinite(training_values).all()
            or not np.isfinite(actual).all()
        ):
            raise ValueError(
                "Training and holdout targets must be finite, "
                "with at least seven training observations."
            )

        model = _train_model(training_history, target_column)

        holdout_features = _add_features(holdout_history)

        # Keep the trend index continuous across the train/holdout split.
        holdout_features["trend"] = np.arange(
            len(training_history),
            len(training_history) + len(holdout_history),
        )

        predictions = model.predict(
            holdout_features[FEATURE_COLUMNS]
        )

        if not np.isfinite(predictions).all():
            raise ValueError("Model predictions contain invalid values.")

        # Repeat the final seven training observations as the baseline.
        # This baseline does not use actual holdout values.
        last_week = training_values[-7:]
        baseline_predictions = np.resize(last_week, len(actual))

        model_mae = float(mean_absolute_error(actual, predictions))
        model_rmse = float(
            np.sqrt(mean_squared_error(actual, predictions))
        )
        baseline_mae = float(
            mean_absolute_error(actual, baseline_predictions)
        )
        baseline_rmse = float(
            np.sqrt(mean_squared_error(actual, baseline_predictions))
        )

        return {
            "status": "evaluated",
            "holdout_days": int(len(actual)),
            "mae": round(model_mae, 3),
            "rmse": round(model_rmse, 3),
            "baseline_mae": round(baseline_mae, 3),
            "baseline_rmse": round(baseline_rmse, 3),
            "better_model": (
                "random_forest"
                if model_mae < baseline_mae
                else "weekly_baseline"
                if baseline_mae < model_mae
                else "tie"
            ),
        }

    except (ValueError, KeyError, TypeError) as exc:
        logger.warning("Forecast holdout evaluation failed: %s", exc)
        return {
            "status": "evaluation_failed",
            "holdout_days": 0,
            "mae": None,
            "rmse": None,
            "baseline_mae": None,
            "baseline_rmse": None,
            "better_model": None,
        }




def _rolling_origin_backtest(
    history: pd.DataFrame,
    target_column: str = "patients",
    holdout_days: int = 7,
    min_training_days: int = 28,
) -> dict:
    """Evaluate forecasts across successive historical holdout windows."""
    if (
        holdout_days < 1
        or min_training_days < 14
        or len(history) < min_training_days + holdout_days
    ):
        return {
            "status": "insufficient_data",
            "windows_evaluated": 0,
            "mae": None,
            "rmse": None,
            "baseline_mae": None,
            "baseline_rmse": None,
            "better_model": None,
        }

    if target_column not in history.columns or "date" not in history.columns:
        return {
            "status": "evaluation_failed",
            "windows_evaluated": 0,
            "mae": None,
            "rmse": None,
            "baseline_mae": None,
            "baseline_rmse": None,
            "better_model": None,
        }

    history = history.copy().reset_index(drop=True)
    model_actual = []
    model_predictions = []
    baseline_predictions = []

    start = min_training_days

    try:
        values = pd.to_numeric(
            history[target_column],
            errors="coerce",
        ).to_numpy(dtype=float)

        dates = pd.to_datetime(history["date"], errors="coerce")

        if not np.isfinite(values).all() or dates.isna().any():
            raise ValueError("History contains invalid dates or target values.")

        if not dates.is_monotonic_increasing or dates.duplicated().any():
            raise ValueError("History dates must be unique and chronological.")

        while start + holdout_days <= len(history):
            training = history.iloc[:start].copy()
            holdout = history.iloc[start:start + holdout_days].copy()

            model = _train_model(training, target_column)
            features = _add_features(holdout)

            # Continue the training trend index into the holdout window.
            features["trend"] = np.arange(start, start + len(holdout))

            predictions = model.predict(features[FEATURE_COLUMNS])

            if not np.isfinite(predictions).all():
                raise ValueError("Model produced non-finite predictions.")

            # Use only the seven most recent training observations.
            last_values = values[start - 7:start]
            baseline = np.resize(last_values, len(holdout))

            model_actual.extend(values[start:start + len(holdout)])
            model_predictions.extend(predictions)
            baseline_predictions.extend(baseline)

            # Advance by one forecast horizon; windows do not overlap.
            start += holdout_days

        actual = np.asarray(model_actual, dtype=float)
        predictions = np.asarray(model_predictions, dtype=float)
        baseline = np.asarray(baseline_predictions, dtype=float)

        if len(actual) == 0:
            raise ValueError("No holdout windows were evaluated.")

        model_mae = float(mean_absolute_error(actual, predictions))
        model_rmse = float(np.sqrt(mean_squared_error(actual, predictions)))
        baseline_mae = float(mean_absolute_error(actual, baseline))
        baseline_rmse = float(np.sqrt(mean_squared_error(actual, baseline)))

        return {
            "status": "evaluated",
            "windows_evaluated": len(actual) // holdout_days,
            "mae": round(model_mae, 3),
            "rmse": round(model_rmse, 3),
            "baseline_mae": round(baseline_mae, 3),
            "baseline_rmse": round(baseline_rmse, 3),
            "better_model": (
                "random_forest"
                if model_mae < baseline_mae
                else "weekly_baseline"
                if baseline_mae < model_mae
                else "tie"
            ),
        }

    except (ValueError, KeyError, TypeError) as exc:
        logger.warning("Rolling-origin backtest failed: %s", exc)
        return {
            "status": "evaluation_failed",
            "windows_evaluated": 0,
            "mae": None,
            "rmse": None,
            "baseline_mae": None,
            "baseline_rmse": None,
            "better_model": None,
        }


def _forecast_metric(
    history: pd.DataFrame,
    target_column: str,
) -> list[dict]:
    """Train a model and forecast the next seven days."""
    model = _train_model(history, target_column)
    future = _create_future_features(history, FORECAST_DAYS)
    predictions = model.predict(future[FEATURE_COLUMNS])

    forecasts = []

    for index, row in future.iterrows():
        prediction = float(predictions[index])

        if not np.isfinite(prediction):
            raise ValueError("The forecasting model returned a non-finite value.")

        forecasts.append(
            {
                "date": row["date"].date().isoformat(),
                "forecast": round(max(0.0, prediction), 2),
            }
        )

    return forecasts


def _allocate_forecast_by_historical_mix(
    hospital_forecast_total: float | None,
    department_rows: list[tuple],
    historical_patient_total: int,
) -> tuple[list[dict], float | None]:
    """Allocate the hospital forecast using observed department shares.

    If department attribution overlaps (for example, duplicate department
    mappings), normalize the observed department counts instead of failing
    the entire Decision Support response. If no historical patients can be
    attributed, keep the complete forecast in the unassigned bucket.
    """
    attributed_total = sum(
        max(0, int(row[2] or 0)) for row in department_rows
    )
    historical_patient_total = max(0, int(historical_patient_total or 0))

    # When department counts exceed the hospital total, this denominator
    # normalizes the department weights so their allocations cannot exceed
    # the hospital-level forecast.
    allocation_denominator = max(
        historical_patient_total,
        attributed_total,
    )

    department_forecasts = []
    for hospital_id, department_name, event_count in department_rows:
        if not department_name:
            continue

        count = max(0, int(event_count or 0))
        share = (
            count / allocation_denominator
            if allocation_denominator > 0
            else 0.0
        )
        projected = (
            float(hospital_forecast_total) * share
            if hospital_forecast_total is not None
            else 0.0
        )
        department_forecasts.append({
            "hospital_id": str(hospital_id),
            "department": str(department_name),
            "forecast": max(0.0, projected),
        })

    # Unattributed registrations are only meaningful when the department
    # counts do not already equal or exceed the hospital patient total.
    unassigned_share = (
        max(0, historical_patient_total - attributed_total)
        / allocation_denominator
        if allocation_denominator > 0
        else 1.0
    )
    unassigned_forecast = (
        float(hospital_forecast_total) * unassigned_share
        if hospital_forecast_total is not None
        else None
    )

    return department_forecasts, unassigned_forecast


def get_demand_forecast(
    db: Session,
    current_user,
    reference_time: datetime | None = None,
) -> dict:
    """Forecast hospital demand using real database records only."""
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

    metrics = [
        ("patients", Patient, Patient.created_at),
        ("appointments", Appointment, Appointment.appointment_time),
        ("admissions", Admission, Admission.admission_time),
    ]

    metric_histories = {}

    for name, model, timestamp_column in metrics:
        daily_counts = _get_daily_counts(
            db=db,
            model=model,
            timestamp_column=timestamp_column,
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
        history = history.rename(columns={"value": name})
        metric_histories[name] = history

    # Forecast each metric independently using real historical records.
    forecasts = {}
    metric_status = {}

    for name, history in metric_histories.items():
        try:
            forecasts[name] = _forecast_real_metric(
                history.rename(columns={name: "value"}),
                target_column="value",
            )

            metric_status[name] = {
                "status": "available",
                "message": None,
            }

        except InsufficientForecastHistoryError as exc:
            logger.info(
                "Demand forecast unavailable for metric '%s': %s",
                name,
                exc,
            )

            forecasts[name] = None

            metric_status[name] = {
                "status": "insufficient_history",
                "message": str(exc),
            }
    historical_data = []
    forecast_data = []

    patient_history = metric_histories["patients"]
    patient_forecast = forecasts["patients"] or []

    for row in patient_history.itertuples(index=False):
        historical_data.append({
            "date": row.date.strftime("%Y-%m-%d"),
            "actual": float(getattr(row, "patients")),
            "forecast": None,
        })

    for item in patient_forecast:
        forecast_data.append({
            "date": item["date"],
            "actual": None,
            "forecast": item["forecast"],
        })

    # Department estimates use patient registrations attributed to
    # the same hospital as the configured department.
    department_statement = (
        select(
            Department.hospital_id,
            Department.name,
            func.count(Patient.id),
        )
        .outerjoin(
            Patient,
            (
                func.lower(func.trim(Patient.department))
                == func.lower(
                    func.trim(
                        func.replace(
                            Department.name,
                            " - ICX Dev",
                            "",
                        )
                    )
                )
            )
            & (Patient.hospital_id == Department.hospital_id)
            & (Patient.created_at >= start_time)
            & (Patient.created_at < end_time),
        )
        .where(Department.hospital_id.is_not(None))
        .group_by(Department.hospital_id, Department.name)
    )

    if not is_admin:
        department_statement = department_statement.where(
            Department.hospital_id == hospital_id
        )

    department_rows = db.execute(department_statement).all()

    # Use the hospital forecast as the single total, then allocate it by the
    # observed department mix. Unattributed registrations remain explicit.
    historical_patient_total = int(patient_history["patients"].sum())
    hospital_forecast_total = (
        sum(item["forecast"] for item in forecasts["patients"])
        if forecasts["patients"] is not None
        else None
    )
    department_forecasts, unassigned_forecast_patients = (
        _allocate_forecast_by_historical_mix(
            hospital_forecast_total,
            department_rows,
            historical_patient_total,
        )
    )

    return {
        "data_source": "PostgreSQL historical hospital records",
        "forecast_horizon_days": FORECAST_DAYS,
        "historical_data": historical_data,
        "forecast_data": forecast_data,

        "total_forecast_patients": (
            sum(item["forecast"] for item in forecasts["patients"])
            if forecasts["patients"] is not None
            else None
        ),

        "total_forecast_appointments": (
            sum(item["forecast"] for item in forecasts["appointments"])
            if forecasts["appointments"] is not None
            else None
        ),

        "total_forecast_admissions": (
            sum(item["forecast"] for item in forecasts["admissions"])
            if forecasts["admissions"] is not None
            else None
        ),

        "metric_status": metric_status,
        "department_forecasts": department_forecasts,
        "unassigned_forecast_patients": unassigned_forecast_patients,
        "forecast_allocation_method": (
            "Hospital forecast allocated by historical department "
            "registration share; unattributed registrations are reported "
            "separately."
        ),
    }


def _get_daily_counts(
    db: Session,
    model,
    timestamp_column,
    start_date,
    end_date,
    hospital_id: int | None,
    is_admin: bool,
) -> dict:
    """Return real daily record counts, keyed by date."""
    statement = (
        select(func.date(timestamp_column), func.count())
        .where(timestamp_column >= start_date)
        .where(timestamp_column < end_date)
    )

    if model is Patient:
        if not is_admin:
            statement = statement.where(Patient.hospital_id == hospital_id)

    elif model is Appointment:
        statement = statement.join(
            Department,
            Appointment.department_id == Department.id,
        )
        if not is_admin:
            statement = statement.where(
                Department.hospital_id == hospital_id
            )

    elif model is Admission:
        statement = (
            statement
            .join(Bed, Admission.bed_id == Bed.id)
            .join(Department, Bed.department_id == Department.id)
        )
        if not is_admin:
            statement = statement.where(
                Department.hospital_id == hospital_id
            )

    statement = statement.group_by(func.date(timestamp_column))
    rows = db.execute(statement).all()

    return {
        pd.Timestamp(row_date).date(): int(count)
        for row_date, count in rows
        if row_date is not None
    }


def _build_history(
    daily_counts: dict,
    start_date,
    end_date,
) -> pd.DataFrame:
    """Build a calendar series using database counts, never fabricated activity."""
    dates = pd.date_range(
        start=start_date,
        end=end_date - timedelta(days=1),
        freq="D",
    )

    return pd.DataFrame({
        "date": dates.date,
        "value": [
            daily_counts.get(day.date(), 0)
            for day in dates
        ],
    })



def _forecast_real_metric(
    history: pd.DataFrame,
    target_column: str = "value",
) -> list[dict]:
    """Forecast from real daily counts when sufficient history exists."""
    if history.empty:
        raise InsufficientForecastHistoryError(
            "Insufficient historical data to produce a forecast."
        )

    if target_column not in history.columns:
        raise ValueError(
            f"Missing forecasting target: {target_column}"
        )

    featured = history.copy()
    featured["date"] = pd.to_datetime(
        featured["date"],
        errors="raise",
    )
    featured[target_column] = pd.to_numeric(
        featured[target_column],
        errors="coerce",
    )

    if featured[target_column].isna().any():
        raise HTTPException(
            status_code=422,
            detail="Historical data contains invalid values.",
        )

    if not np.isfinite(featured[target_column]).all():
        raise HTTPException(
            status_code=422,
            detail="Historical data contains non-finite values.",
        )

    if len(featured) < 14:
        raise InsufficientForecastHistoryError(
            "At least 14 calendar days of historical data "
            "are required to produce a forecast."
        )

    if featured[target_column].sum() < 14:
        raise InsufficientForecastHistoryError(
            "Insufficient historical activity to produce a forecast."
        )

    featured = _add_features(featured)
    model = _train_model(featured, target_column=target_column)
    future = _create_future_features(
        featured,
        days=FORECAST_DAYS,
    )

    predictions = model.predict(future[FEATURE_COLUMNS])

    if not np.isfinite(predictions).all():
        raise ValueError(
            "The forecasting model returned non-finite predictions."
        )

    predictions = np.maximum(predictions, 0)

    return [
        {
            "date": row_date.strftime("%Y-%m-%d"),
            "forecast": float(prediction),
        }
        for row_date, prediction in zip(future["date"], predictions)
    ]
