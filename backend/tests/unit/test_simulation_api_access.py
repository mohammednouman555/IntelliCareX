from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.v1.endpoints.simulation import (
    SIMULATION_CONTROL_ROLES,
    SIMULATION_VIEW_ROLES,
    _require_hospital,
    _require_role,
    get_service,
    router,
)
from app.api.dependencies.auth import get_current_user
from app.db.session import get_db


class ExistingHospitalSession:
    def get(self, _model, hospital_id):
        return SimpleNamespace(id=hospital_id)


def build_client(user, service=None):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: ExistingHospitalSession()
    if service is not None:
        app.dependency_overrides[get_service] = lambda: service
    return TestClient(app)


def test_hospital_user_cannot_access_another_hospital():
    user = SimpleNamespace(role="HospitalAdmin", hospital_id=uuid4())

    with pytest.raises(HTTPException) as exc_info:
        _require_hospital(ExistingHospitalSession(), user, uuid4())

    assert exc_info.value.status_code == 404


def test_api_rejects_cross_hospital_run_listing():
    user = SimpleNamespace(role="HospitalAdmin", hospital_id=uuid4())
    response = build_client(user).get(
        "/simulation/runs",
        params={"hospital_id": str(uuid4())},
    )

    assert response.status_code == 404


def test_api_requires_control_role_to_create_configuration():
    user = SimpleNamespace(role="Doctor", hospital_id=uuid4())
    response = build_client(user).post(
        "/simulation/configurations",
        json={
            "hospital_id": str(user.hospital_id),
            "name": "Unauthorized configuration",
        },
    )

    assert response.status_code == 403


def test_admin_can_access_a_selected_existing_hospital():
    hospital_id = uuid4()
    user = SimpleNamespace(role="Admin", hospital_id=None)

    assert (
        _require_hospital(
            ExistingHospitalSession(),
            user,
            hospital_id,
        )
        == hospital_id
    )


def test_read_only_roles_cannot_control_simulations():
    user = SimpleNamespace(role="Doctor")

    _require_role(user, SIMULATION_VIEW_ROLES)

    with pytest.raises(HTTPException) as exc_info:
        _require_role(user, SIMULATION_CONTROL_ROLES)

    assert exc_info.value.status_code == 403


@pytest.mark.parametrize(
    ("path_suffix", "event_status", "expected_filter"),
    [
        ("events", "processed", None),
        ("failed-events", "failed", "failed"),
    ],
)
def test_event_listing_endpoints_return_list_response(
    path_suffix,
    event_status,
    expected_filter,
):
    hospital_id = uuid4()
    run_id = uuid4()
    event_id = uuid4()
    timestamp = datetime.now(timezone.utc)
    event = SimpleNamespace(
        id=event_id,
        run_id=run_id,
        hospital_id=hospital_id,
        event_type="patient_arrival",
        idempotency_key="test-event",
        payload={},
        status=event_status,
        attempts=1,
        scheduled_at=timestamp,
        claimed_at=None,
        processed_at=timestamp,
        error_message=None,
        created_at=timestamp,
    )

    class EventListingService:
        def __init__(self):
            self.list_events_args = None

        def get_run(self, requested_run_id, requested_hospital_id):
            assert requested_run_id == run_id
            assert requested_hospital_id == hospital_id
            return SimpleNamespace(id=run_id, hospital_id=hospital_id)

        def list_events(self, *args, **kwargs):
            self.list_events_args = (args, kwargs)
            return [event]

    service = EventListingService()
    user = SimpleNamespace(role="Admin", hospital_id=None)
    response = build_client(user, service).get(
        f"/simulation/runs/{run_id}/{path_suffix}",
        params={"hospital_id": str(hospital_id)},
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [str(event_id)]
    assert service.list_events_args[0] == (run_id, hospital_id)
    assert service.list_events_args[1]["status"] == expected_filter
