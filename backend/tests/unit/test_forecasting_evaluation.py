
import numpy as np
import pandas as pd
import pytest

from app.services.forecasting_service import (
    FEATURE_COLUMNS,
    InsufficientForecastHistoryError,
    _add_features,
    _evaluate_holdout,
    _forecast_real_metric,
    _rolling_origin_backtest,
)


def make_history(days=60):
    dates = pd.date_range(
        start="2026-08-01",
        periods=days,
        freq="D",
    )

    return pd.DataFrame({
        "date": dates,
        "patients": [
            float(10 + (index % 7) + index * 0.1)
            for index in range(days)
        ],
    })


def make_metric_history(days=60, daily_activity=2.0):
    dates = pd.date_range(
        start="2026-08-01",
        periods=days,
        freq="D",
    )

    return pd.DataFrame({
        "date": dates,
        "value": [daily_activity] * days,
    })


def test_add_features_creates_expected_columns():
    history = make_history()
    featured = _add_features(history)

    for column in FEATURE_COLUMNS:
        assert column in featured.columns

    assert len(featured) == len(history)
    assert featured["trend"].tolist() == list(range(len(history)))


def test_holdout_evaluation_returns_valid_metrics():
    history = make_history()

    result = _evaluate_holdout(
        history,
        target_column="patients",
        holdout_days=7,
    )

    assert result["status"] == "evaluated"
    assert result["holdout_days"] == 7
    assert result["mae"] is not None
    assert result["rmse"] is not None
    assert np.isfinite(result["mae"])
    assert np.isfinite(result["rmse"])
    assert result["mae"] >= 0
    assert result["rmse"] >= 0


def test_holdout_evaluation_rejects_insufficient_rows():
    history = make_history(days=7)

    result = _evaluate_holdout(
        history,
        target_column="patients",
        holdout_days=7,
    )

    assert result["status"] == "insufficient_data"
    assert result["holdout_days"] == 0
    assert result["mae"] is None
    assert result["rmse"] is None


def test_holdout_evaluation_handles_missing_target_column():
    history = make_history().drop(columns=["patients"])

    result = _evaluate_holdout(
        history,
        target_column="patients",
        holdout_days=7,
    )

    assert result["status"] == "evaluation_failed"
    assert result["mae"] is None
    assert result["rmse"] is None



def test_holdout_evaluation_compares_weekly_baseline():
    history = make_history(days=60)

    result = _evaluate_holdout(
        history,
        target_column="patients",
        holdout_days=7,
    )

    assert result["status"] == "evaluated"
    assert result["holdout_days"] == 7

    assert result["baseline_mae"] is not None
    assert result["baseline_rmse"] is not None
    assert result["baseline_mae"] >= 0
    assert result["baseline_rmse"] >= 0

    assert result["better_model"] in {
        "random_forest",
        "weekly_baseline",
        "tie",
    }



def test_rolling_origin_backtest_compares_models_across_windows():
    history = make_history(days=60)

    result = _rolling_origin_backtest(
        history,
        target_column="patients",
        holdout_days=7,
        min_training_days=28,
    )

    assert result["status"] == "evaluated"
    assert result["windows_evaluated"] == 4

    for metric in ("mae", "rmse", "baseline_mae", "baseline_rmse"):
        assert result[metric] is not None
        assert np.isfinite(result[metric])
        assert result[metric] >= 0

    assert result["better_model"] in {
        "random_forest",
        "weekly_baseline",
        "tie",
    }


def test_rolling_origin_backtest_rejects_insufficient_history():
    history = make_history(days=30)

    result = _rolling_origin_backtest(
        history,
        target_column="patients",
        holdout_days=7,
        min_training_days=28,
    )

    assert result["status"] == "insufficient_data"
    assert result["windows_evaluated"] == 0


def test_forecast_rejects_empty_history():
    history = make_metric_history(days=0)

    with pytest.raises(InsufficientForecastHistoryError):
        _forecast_real_metric(history)


def test_forecast_rejects_fewer_than_14_rows():
    history = make_metric_history(days=13)

    with pytest.raises(InsufficientForecastHistoryError):
        _forecast_real_metric(history)


def test_forecast_rejects_insufficient_total_activity():
    history = make_metric_history(
        days=60,
        daily_activity=0.1,
    )

    with pytest.raises(InsufficientForecastHistoryError):
        _forecast_real_metric(history)


@pytest.mark.parametrize(
    "invalid_value",
    [np.nan, np.inf, -np.inf, "invalid"],
)
def test_forecast_rejects_invalid_target_values(invalid_value):
    history = make_metric_history()
    history["value"] = history["value"].astype(object)
    history.loc[0, "value"] = invalid_value

    with pytest.raises(Exception):
        _forecast_real_metric(history)


def test_forecast_returns_seven_valid_predictions():
    history = make_metric_history()

    result = _forecast_real_metric(history)

    assert len(result) == 7

    for item in result:
        assert "date" in item
        assert "forecast" in item
        assert np.isfinite(item["forecast"])
        assert item["forecast"] >= 0