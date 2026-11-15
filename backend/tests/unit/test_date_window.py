
from datetime import datetime, timedelta, timezone

import pytest

from app.core.date_window import (
    HISTORICAL_DAYS,
    get_historical_window,
)


def test_default_window_is_100_days():
    start, end = get_historical_window()

    assert end - start == timedelta(days=100)
    assert start.tzinfo is not None
    assert end.tzinfo is not None


def test_window_uses_supplied_reference_time():
    reference = datetime(
        2026, 11, 7, 19, 30,
        tzinfo=timezone.utc,
    )

    start, end = get_historical_window(end=reference)

    assert end == reference
    assert start == reference - timedelta(days=100)


def test_window_supports_custom_duration():
    reference = datetime(
        2026, 11, 7, 19, 30,
        tzinfo=timezone.utc,
    )

    start, end = get_historical_window(
        days=30,
        end=reference,
    )

    assert end - start == timedelta(days=30)


@pytest.mark.parametrize("days", [0, -1, -100, True])
def test_window_rejects_invalid_duration(days):
    with pytest.raises(ValueError):
        get_historical_window(days=days)


def test_window_rejects_naive_reference_time():
    reference = datetime(2026, 11, 7, 19, 30)

    with pytest.raises(ValueError):
        get_historical_window(end=reference)


def test_window_normalises_reference_time_to_utc():
    from datetime import timedelta

    reference = datetime(
        2026, 11, 9, 22, 0,
        tzinfo=timezone(timedelta(hours=5, minutes=30)),
    )

    start, end = get_historical_window(end=reference)

    assert end == reference.astimezone(timezone.utc)
    assert end.tzinfo == timezone.utc
    assert start == end - timedelta(days=HISTORICAL_DAYS)
