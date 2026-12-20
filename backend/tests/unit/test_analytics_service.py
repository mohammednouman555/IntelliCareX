from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.services.analytics_service import (
    _hospital_id,
    get_analytics_overview,
)


def test_admin_analytics_is_global():
    user = SimpleNamespace(role="Admin", hospital_id=None)
    assert _hospital_id(user) is None


def test_hospital_user_analytics_is_scoped_to_assigned_hospital():
    hospital_id = "hospital-123"
    user = SimpleNamespace(role="HospitalAdmin", hospital_id=hospital_id)
    assert _hospital_id(user) == hospital_id


def test_non_admin_without_hospital_is_rejected():
    user = SimpleNamespace(role="Doctor", hospital_id=None)
    with pytest.raises(HTTPException) as exc:
        _hospital_id(user)
    assert exc.value.status_code == 403


@pytest.mark.parametrize(
    ("start_at", "end_at"),
    [
        (datetime(2026, 12, 1, tzinfo=timezone.utc), None),
        (
            datetime(2026, 12, 1),
            datetime(2026, 12, 2, tzinfo=timezone.utc),
        ),
        (
            datetime(2026, 12, 2, tzinfo=timezone.utc),
            datetime(2026, 12, 1, tzinfo=timezone.utc),
        ),
    ],
)
def test_analytics_rejects_incomplete_or_invalid_date_ranges(
    start_at,
    end_at,
):
    db = MagicMock()
    user = SimpleNamespace(role="Admin", hospital_id=None)

    with pytest.raises(HTTPException) as exc:
        get_analytics_overview(
            db,
            user,
            start_at=start_at,
            end_at=end_at,
        )

    assert exc.value.status_code == 422
    db.scalar.assert_not_called()


def test_analytics_date_range_filters_patients_and_appointments_by_time():
    db = MagicMock()
    db.scalar.return_value = 0
    db.scalars.return_value.all.return_value = []
    db.execute.return_value.all.return_value = []
    user = SimpleNamespace(role="HospitalAdmin", hospital_id="hospital-1")
    start_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    end_at = datetime(2026, 12, 2, tzinfo=timezone.utc)

    get_analytics_overview(
        db,
        user,
        start_at=start_at,
        end_at=end_at,
    )

    statements = [call.args[0] for call in db.scalar.call_args_list]
    patient_statement = next(
        statement for statement in statements
        if "patients.created_at" in str(statement)
    )
    appointment_statement = next(
        statement for statement in statements
        if "appointments.appointment_time" in str(statement)
    )

    assert "patients.hospital_id" in str(patient_statement)
    assert "patients.created_at >=" in str(patient_statement)
    assert "patients.created_at <" in str(patient_statement)
    assert "patients.hospital_id" in str(appointment_statement)
    assert "appointments.appointment_time >=" in str(appointment_statement)
    assert "appointments.appointment_time <" in str(appointment_statement)
