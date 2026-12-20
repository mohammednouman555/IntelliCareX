from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.rbac import require_roles
from app.api.v1.endpoints import (
    admissions,
    appointments,
    beds,
    departments,
    staff,
)
from app.core.exceptions import AppException, app_exception_handler
from app.db.session import get_db


MODULES = [
    (
        "departments",
        departments.router,
        "/api/v1/departments/",
        "department",
        departments,
        "list_departments",
        "get_department",
    ),
    (
        "staff",
        staff.router,
        "/api/v1/staff/",
        "staff",
        staff,
        "list_staff",
        "get_staff",
    ),
    (
        "beds",
        beds.router,
        "/api/v1/beds/",
        "bed",
        beds,
        "list_beds",
        "get_bed",
    ),
    (
        "appointments",
        appointments.router,
        "/api/v1/appointments/",
        "appointment",
        appointments,
        "list_appointments",
        "get_appointment",
    ),
    (
        "admissions",
        admissions.router,
        "/api/v1/admissions/",
        "admission",
        admissions,
        "list_admissions",
        "get_admission",
    ),
]


def make_client(user, db=None):
    app = FastAPI()
    app.add_exception_handler(AppException, app_exception_handler)
    for _, router, _, _, _, _, _ in MODULES:
        app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db or MagicMock()
    return TestClient(app)


@pytest.mark.parametrize(
    ("module", "_router", "path", "_singular", "endpoint_module", "list_name", "_detail_name"),
    MODULES,
    ids=[item[0] for item in MODULES],
)
def test_http_list_forwards_authenticated_hospital_user(
    monkeypatch,
    module,
    _router,
    path,
    _singular,
    endpoint_module,
    list_name,
    _detail_name,
):
    hospital_id = uuid4()
    user = SimpleNamespace(role="Doctor", hospital_id=hospital_id)
    received = {}

    def list_records(*args, **kwargs):
        received.update(kwargs)
        return []

    monkeypatch.setattr(endpoint_module, list_name, list_records)
    response = make_client(user).get(path)

    assert response.status_code == 200
    assert response.json() == []
    assert received["current_user"] is user


@pytest.mark.parametrize(
    ("module", "_router", "path", "_singular", "endpoint_module", "_list_name", "detail_name"),
    MODULES,
    ids=[item[0] for item in MODULES],
)
def test_http_detail_returns_404_for_cross_hospital_record(
    monkeypatch,
    module,
    _router,
    path,
    _singular,
    endpoint_module,
    _list_name,
    detail_name,
):
    user = SimpleNamespace(role="Doctor", hospital_id=uuid4())
    record_id = uuid4()

    def get_record(*_args, **_kwargs):
        raise AppException(
            f"{module[:-1].capitalize()} not found.",
            404,
            f"{module.upper()}_NOT_FOUND",
        )

    monkeypatch.setattr(endpoint_module, detail_name, get_record)
    response = make_client(user).get(f"{path}{record_id}")

    assert response.status_code == 404
    assert "error" in response.json()


@pytest.mark.parametrize(
    ("module", "_router", "path", "_singular", "_endpoint_module", "_list_name", "_detail_name"),
    MODULES,
    ids=[item[0] for item in MODULES],
)
def test_http_rejects_unassigned_hospital_scoped_user(
    module,
    _router,
    path,
    _singular,
    _endpoint_module,
    _list_name,
    _detail_name,
):
    user = SimpleNamespace(role="HospitalAdmin", hospital_id=None)
    response = make_client(user).get(path)

    assert response.status_code in (403, 404)


@pytest.mark.parametrize(
    ("module", "_router", "path", "_singular", "endpoint_module", "list_name", "_detail_name"),
    MODULES,
    ids=[item[0] for item in MODULES],
)
def test_http_admin_list_can_reach_service_without_hospital_filter(
    monkeypatch,
    module,
    _router,
    path,
    _singular,
    endpoint_module,
    list_name,
    _detail_name,
):
    user = SimpleNamespace(role="Admin", hospital_id=None)
    received = {}

    def list_records(*args, **kwargs):
        received.update(kwargs)
        return []

    monkeypatch.setattr(endpoint_module, list_name, list_records)
    response = make_client(user).get(path)

    assert response.status_code == 200
    assert received["current_user"] is user
