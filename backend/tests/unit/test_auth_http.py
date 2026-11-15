from uuid import uuid4

from app.api.dependencies.auth import get_current_user
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.db.models.user import User
from app.db.session import get_db
from app.main import app


client = TestClient(app)


def test_me_without_token_returns_401():
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_me_with_invalid_token_returns_401():
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert response.status_code == 401


def test_admin_endpoint_without_token_returns_401():
    response = client.get("/api/v1/auth/admin-test")
    assert response.status_code == 401


def test_admin_endpoint_with_invalid_token_returns_401():
    response = client.get(
        "/api/v1/auth/admin-test",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert response.status_code == 401


def test_expired_token_returns_401():
    token = create_access_token(
        subject="103a502a-83e2-4e08-82e6-9d32e4b5f34f",
        role="Admin",
        expires_minutes=-1,
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_login_with_invalid_credentials_returns_401():
    response = client.post(
        "/api/v1/auth/login",
        json={
            "username": "nonexistent_test_user",
            "password": "WrongPassword@123",
        },
    )

    assert response.status_code == 401


def test_admin_only_endpoint_rejects_valid_doctor_token():
    doctor_id = uuid4()

    doctor = User(
        id=doctor_id,
        username="http_test_doctor",
        email="http_test_doctor@example.test",
        full_name="HTTP Test Doctor",
        password_hash="not-used-in-this-test",
        role="Doctor",
        is_active=True,
    )

    def override_current_user():
        return doctor

    app.dependency_overrides[get_current_user] = override_current_user

    try:
        token = create_access_token(
            subject=str(doctor_id),
            role="Doctor",
        )

        response = client.get(
            "/api/v1/auth/admin-test",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)
