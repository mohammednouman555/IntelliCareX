
"""Shared rolling historical date-window utilities."""

from datetime import datetime, timedelta, timezone


HISTORICAL_DAYS = 100


def get_historical_window(
    days: int = HISTORICAL_DAYS,
    end: datetime | None = None,
) -> tuple[datetime, datetime]:
    """Return a timezone-aware rolling historical window.

    The window uses an inclusive start and exclusive end:
        start <= record_timestamp < end
    """
    if not isinstance(days, int) or isinstance(days, bool) or days <= 0:
        raise ValueError("Historical window days must be a positive integer.")

    reference_time = end or datetime.now(timezone.utc)

    if reference_time.tzinfo is None or reference_time.utcoffset() is None:
        raise ValueError("Reference time must be timezone-aware.")

    reference_time = reference_time.astimezone(timezone.utc)
    start_time = reference_time - timedelta(days=days)

    return start_time, reference_time
