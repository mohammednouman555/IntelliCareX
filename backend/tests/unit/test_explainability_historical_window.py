from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import explainability_service


def test_explainability_uses_shared_utc_historical_window(monkeypatch):
    reference = datetime(2026, 11, 9, 16, 30, tzinfo=timezone.utc)
    expected_start = reference - timedelta(days=100)
    captured = {}

    monkeypatch.setattr(
        explainability_service,
        "get_historical_window",
        lambda end=None: (expected_start, end or reference),
    )

    def capture_daily_counts(**kwargs):
        captured.update(kwargs)
        return {}

    monkeypatch.setattr(
        explainability_service,
        "_get_daily_counts",
        capture_daily_counts,
    )

    user = SimpleNamespace(role="Admin", hospital_id=None)

    with pytest.raises(HTTPException) as exc_info:
        explainability_service.get_demand_explanations(object(), user)

    assert exc_info.value.status_code == 422
    assert captured["start_date"] == expected_start
    assert captured["end_date"] == reference
