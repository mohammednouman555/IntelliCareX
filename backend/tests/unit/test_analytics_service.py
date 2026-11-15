from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services.analytics_service import _hospital_id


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
