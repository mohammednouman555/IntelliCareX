
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import forecasting_service


class FakeResult:
    def all(self):
        return []


class FakeDB:
    def execute(self, statement):
        return FakeResult()


def setup_forecast_service(monkeypatch):
    """Mock database count retrieval while retaining real service logic."""

    def fake_daily_counts(
        db,
        model,
        timestamp_column,
        start_date,
        end_date,
        hospital_id,
        is_admin,
    ):
        return {}

    monkeypatch.setattr(
        forecasting_service,
        "_get_daily_counts",
        fake_daily_counts,
    )

    user = SimpleNamespace(
        role="Admin",
        hospital_id=None,
    )

    return FakeDB(), user


def make_forecast(value):
    return [
        {
            "date": (date.today() + timedelta(days=day)).isoformat(),
            "forecast": float(value),
        }
        for day in range(1, 8)
    ]


def test_service_returns_all_available_metric_forecasts(monkeypatch):
    db, user = setup_forecast_service(monkeypatch)

    monkeypatch.setattr(
        forecasting_service,
        "_forecast_real_metric",
        lambda history, target_column: make_forecast(10),
    )

    result = forecasting_service.get_demand_forecast(db, user)

    assert result["total_forecast_patients"] == 70
    assert result["total_forecast_appointments"] == 70
    assert result["total_forecast_admissions"] == 70

    assert all(
        result["metric_status"][metric]["status"] == "available"
        for metric in ("patients", "appointments", "admissions")
    )

    assert len(result["historical_data"]) == forecasting_service.HISTORICAL_DAYS
    assert len(result["forecast_data"]) == 7


def test_service_handles_insufficient_metric_independently(monkeypatch):
    db, user = setup_forecast_service(monkeypatch)

    def fake_forecast(history, target_column):
        if "value" in history.columns:
            # Identify the metric by the original call sequence.
            metric_index = calls["count"]
            calls["count"] += 1

            if metric_index == 1:
                raise forecasting_service.InsufficientForecastHistoryError(
                    "Insufficient appointment history."
                )

        return make_forecast(10)

    calls = {"count": 0}

    monkeypatch.setattr(
        forecasting_service,
        "_forecast_real_metric",
        fake_forecast,
    )

    result = forecasting_service.get_demand_forecast(db, user)

    assert result["total_forecast_patients"] == 70
    assert result["total_forecast_appointments"] is None
    assert result["total_forecast_admissions"] == 70

    assert result["metric_status"]["patients"]["status"] == "available"

    assert (
        result["metric_status"]["appointments"]["status"]
        == "insufficient_history"
    )

    assert result["metric_status"]["appointments"]["message"] == (
        "Insufficient appointment history."
    )

    assert result["metric_status"]["admissions"]["status"] == "available"

    # Patient chart remains available.
    assert len(result["historical_data"]) == forecasting_service.HISTORICAL_DAYS
    assert len(result["forecast_data"]) == 7


def test_service_handles_all_metrics_insufficient(monkeypatch):
    db, user = setup_forecast_service(monkeypatch)

    def insufficient_forecast(history, target_column):
        raise forecasting_service.InsufficientForecastHistoryError(
            "Insufficient historical activity."
        )

    monkeypatch.setattr(
        forecasting_service,
        "_forecast_real_metric",
        insufficient_forecast,
    )

    result = forecasting_service.get_demand_forecast(db, user)

    for metric in ("patients", "appointments", "admissions"):
        assert result[f"total_forecast_{metric}"] is None
        assert (
            result["metric_status"][metric]["status"]
            == "insufficient_history"
        )

    assert len(result["historical_data"]) == forecasting_service.HISTORICAL_DAYS
    assert result["forecast_data"] == []


def test_service_propagates_unexpected_forecasting_errors(monkeypatch):
    db, user = setup_forecast_service(monkeypatch)

    def failing_forecast(history, target_column):
        raise ValueError("Unexpected model validation failure.")

    monkeypatch.setattr(
        forecasting_service,
        "_forecast_real_metric",
        failing_forecast,
    )

    with pytest.raises(
        ValueError,
        match="Unexpected model validation failure",
    ):
        forecasting_service.get_demand_forecast(db, user)


def test_service_uses_shared_utc_historical_window(monkeypatch):
    db, user = setup_forecast_service(monkeypatch)
    reference = datetime(2026, 11, 9, 16, 30, tzinfo=timezone.utc)
    expected_start = reference - timedelta(days=100)
    captured_windows = []

    monkeypatch.setattr(
        forecasting_service,
        "get_historical_window",
        lambda end=None: (expected_start, reference),
    )

    def capture_daily_counts(**kwargs):
        captured_windows.append((kwargs["start_date"], kwargs["end_date"]))
        return {}

    monkeypatch.setattr(
        forecasting_service,
        "_get_daily_counts",
        capture_daily_counts,
    )
    monkeypatch.setattr(
        forecasting_service,
        "_forecast_real_metric",
        lambda history, target_column: make_forecast(10),
    )

    result = forecasting_service.get_demand_forecast(db, user)

    assert captured_windows == [(expected_start, reference)] * 3
    assert len(result["historical_data"]) == forecasting_service.HISTORICAL_DAYS
    assert len(result["forecast_data"]) == forecasting_service.FORECAST_DAYS


def test_department_forecasts_reconcile_with_hospital_total():
    rows = [
        ("hospital-1", "Cardiology", 30),
        ("hospital-1", "Emergency", 40),
        ("hospital-1", "Pediatrics", 10),
    ]

    departments, unassigned = (
        forecasting_service._allocate_forecast_by_historical_mix(
            98.8,
            rows,
            100,
        )
    )

    department_total = sum(item["forecast"] for item in departments)
    assert department_total == pytest.approx(79.04)
    assert unassigned == pytest.approx(19.76)
    assert department_total + unassigned == pytest.approx(98.8)


def test_department_forecast_allocation_preserves_historical_mix():
    rows = [
        ("hospital-1", "Cardiology", 25),
        ("hospital-1", "Emergency", 50),
        ("hospital-1", "Pediatrics", 25),
    ]

    departments, unassigned = (
        forecasting_service._allocate_forecast_by_historical_mix(
            70.0,
            rows,
            100,
        )
    )

    assert [item["forecast"] for item in departments] == [17.5, 35.0, 17.5]
    assert unassigned == pytest.approx(0.0)
    assert sum(item["forecast"] for item in departments) == pytest.approx(70.0)


def test_department_forecast_allocation_normalizes_overlapping_attribution():
    rows = [
        ("hospital-1", "Cardiology", 70),
        ("hospital-1", "Cardiology duplicate", 40),
    ]

    departments, unassigned = (
        forecasting_service._allocate_forecast_by_historical_mix(
            70.0,
            rows,
            100,
        )
    )

    assert sum(item["forecast"] for item in departments) == pytest.approx(70.0)
    assert unassigned == pytest.approx(0.0)


def test_department_forecast_keeps_total_unassigned_without_history():
    departments, unassigned = (
        forecasting_service._allocate_forecast_by_historical_mix(
            70.0,
            [],
            0,
        )
    )

    assert departments == []
    assert unassigned == pytest.approx(70.0)
