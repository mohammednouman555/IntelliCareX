from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models.department import Department
from app.db.models.hospital import Hospital
from app.db.models.staff import Staff
from app.db.models.user import User
from app.db.session import engine, get_db
from app.main import app


client = TestClient(app)



@pytest.fixture
def auth_db_session():
    """Share a rollback-only test transaction with API requests."""
    connection = engine.connect()
    outer_transaction = connection.begin()
    db = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        database_name = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if database_name != "intellicarex_test":
            pytest.fail(
                "Safety check failed: expected intellicarex_test, "
                f"connected to {database_name!r}."
            )

        def override_get_db():
            yield db

        app.dependency_overrides[get_db] = override_get_db

        yield db

    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


@pytest.fixture
def doctor_user(auth_db_session: Session):
    suffix = uuid4().hex[:12]

    hospital = Hospital(
        name=f"Auth Test Hospital {suffix}",
        code=f"AUTH-H-{suffix}",
        city="Hyderabad",
    )
    auth_db_session.add(hospital)
    auth_db_session.flush()

    department = Department(
        name=f"Auth Test Department {suffix}",
        code=f"AUTH-D-{suffix}",
        capacity=30,
        hospital_id=hospital.id,
    )
    auth_db_session.add(department)
    auth_db_session.flush()

    staff = Staff(
        staff_code=f"AUTH-S-{suffix}",
        full_name="HTTP Integration Doctor",
        role="Doctor",
        specialization="General Medicine",
        department_id=department.id,
        status="Active",
    )
    auth_db_session.add(staff)
    auth_db_session.flush()

    user = User(
        id=uuid4(),
        username=f"http_doctor_{uuid4().hex[:10]}",
        email=f"{uuid4().hex[:12]}@example.test",
        full_name="HTTP Integration Doctor",
        password_hash=hash_password("TestPassword@12345"),
        role="Doctor",
        hospital_id=hospital.id,
        staff_id=staff.id,
        is_active=True,
    )

    auth_db_session.add(user)
    auth_db_session.flush()

    return user

@pytest.fixture
def admin_user(auth_db_session: Session):
    user = User(
        id=uuid4(),
        username=f"http_admin_{uuid4().hex[:10]}",
        email=f"{uuid4().hex[:12]}@example.test",
        full_name="HTTP Integration Admin",
        password_hash=hash_password("TestPassword@12345"),
        role="Admin",
        hospital_id=None,
        is_active=True,
    )

    auth_db_session.add(user)
    auth_db_session.flush()

    return user


def test_postgres_login_with_valid_credentials(
    doctor_user: User,
):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "username": doctor_user.username,
            "password": "TestPassword@12345",
        },
    )

    assert response.status_code == 200

    data = response.json()
    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["id"] == str(doctor_user.id)
    assert data["user"]["role"] == "Doctor"


def test_postgres_me_accepts_valid_token(
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(doctor_user.id),
        role=doctor_user.role,
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(doctor_user.id)
    assert response.json()["username"] == doctor_user.username


def test_postgres_doctor_cannot_access_admin_endpoint(
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(doctor_user.id),
        role=doctor_user.role,
    )

    response = client.get(
        "/api/v1/auth/admin-test",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


def test_postgres_inactive_user_cannot_log_in(
    auth_db_session: Session,
):
    user = User(
        id=uuid4(),
        username=f"inactive_{uuid4().hex[:10]}",
        email=f"{uuid4().hex[:12]}@example.test",
        full_name="Inactive Integration User",
        password_hash=hash_password("TestPassword@12345"),
        role="Doctor",
        hospital_id=None,
        is_active=False,
    )

    auth_db_session.add(user)
    auth_db_session.flush()

    response = client.post(
        "/api/v1/auth/login",
        json={
            "username": user.username,
            "password": "TestPassword@12345",
        },
    )

    assert response.status_code == 401


def test_postgres_admin_can_list_users(
    admin_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(admin_user.id),
        role=admin_user.role,
    )

    response = client.get(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200

    usernames = [
        user["username"]
        for user in response.json()
    ]
    assert admin_user.username in usernames


def test_postgres_doctor_cannot_list_users(
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(doctor_user.id),
        role=doctor_user.role,
    )

    response = client.get(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


def test_postgres_admin_can_create_user(
    admin_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(admin_user.id),
        role=admin_user.role,
    )

    response = client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": f"created_{uuid4().hex[:10]}",
            "email": f"{uuid4().hex[:12]}@example.com",
            "full_name": "Created Integration User",
            "password": "NewUser@123456",
            "role": "Receptionist",
        },
    )

    assert response.status_code == 201

    data = response.json()
    assert data["role"] == "Receptionist"
    assert data["full_name"] == "Created Integration User"
    assert data["is_active"] is True


def test_postgres_admin_cannot_create_doctor_without_staff(
    admin_user: User,
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(admin_user.id),
        role=admin_user.role,
    )

    response = client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": f"missing_staff_{uuid4().hex[:10]}",
            "email": f"{uuid4().hex[:12]}@example.com",
            "full_name": "Doctor Without Staff",
            "password": "NewUser@123456",
            "role": "Doctor",
            "hospital_id": str(doctor_user.hospital_id),
        },
    )

    assert response.status_code == 409
    assert "require a linked Staff record" in response.json()["detail"]


def test_postgres_admin_cannot_assign_staff_to_non_doctor(
    admin_user: User,
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(admin_user.id),
        role=admin_user.role,
    )

    response = client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": f"invalid_staff_role_{uuid4().hex[:10]}",
            "email": f"{uuid4().hex[:12]}@example.com",
            "full_name": "Receptionist With Staff",
            "password": "NewUser@123456",
            "role": "Receptionist",
            "staff_id": str(doctor_user.staff_id),
        },
    )

    assert response.status_code == 409
    assert "Only Doctor accounts can be linked" in response.json()["detail"]


def test_postgres_admin_cannot_assign_nonexistent_staff_to_doctor(
    admin_user: User,
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(admin_user.id),
        role=admin_user.role,
    )

    response = client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": f"unknown_staff_{uuid4().hex[:10]}",
            "email": f"{uuid4().hex[:12]}@example.com",
            "full_name": "Doctor With Unknown Staff",
            "password": "NewUser@123456",
            "role": "Doctor",
            "hospital_id": str(doctor_user.hospital_id),
            "staff_id": str(uuid4()),
        },
    )

    assert response.status_code == 409
    assert "Linked Staff record does not exist" in response.json()["detail"]


def test_postgres_doctor_cannot_create_user(
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(doctor_user.id),
        role=doctor_user.role,
    )

    response = client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": f"blocked_{uuid4().hex[:10]}",
            "email": f"{uuid4().hex[:12]}@example.test",
            "full_name": "Unauthorized User",
            "password": "NewUser@123456",
            "role": "Receptionist",
        },
    )

    assert response.status_code == 403


def test_postgres_admin_can_update_user(
    admin_user: User,
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(admin_user.id),
        role=admin_user.role,
    )

    response = client.patch(
        f"/api/v1/auth/users/{doctor_user.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"full_name": "Updated Integration Doctor"},
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Updated Integration Doctor"


def test_postgres_doctor_cannot_update_user(
    doctor_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(doctor_user.id),
        role=doctor_user.role,
    )

    response = client.patch(
        f"/api/v1/auth/users/{doctor_user.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"full_name": "Unauthorized Update"},
    )

    assert response.status_code == 403


def test_postgres_last_admin_cannot_deactivate_self(
    admin_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(admin_user.id),
        role=admin_user.role,
    )

    response = client.patch(
        f"/api/v1/auth/users/{admin_user.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"is_active": False},
    )

    assert response.status_code == 409
    assert "cannot deactivate your own account" in (
        response.json()["detail"].lower()
    )



def test_decision_support_uses_postgres_data(
    auth_db_session: Session,
    admin_user: User,
):
    from app.core.security import create_access_token

    token = create_access_token(
        subject=str(admin_user.id),
        role=admin_user.role,
    )

    response = client.get(
        "/api/v1/decision-support/overview",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["departments"]
    assert data["summary"]
    assert data["recommendations"]
    assert data["data_source"] == (
        "PostgreSQL hospital records with "
        "simulated Digital Twin estimates"
    )

    department_names = {
        item["department"]
        for item in data["departments"]
    }

    assert all(department_names)
    assert all(
        item["forecast_demand"] >= 0
        for item in data["departments"]
    )
