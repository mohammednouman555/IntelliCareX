from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models.user import User
from app.db.session import engine
from app.schemas.auth import UserUpdateRequest
from app.services.user_management_service import (
    UserManagementError,
    lock_admin_membership_changes,
    update_user,
)



@pytest.fixture
def db_session():
    """Run each test in a transaction that is rolled back afterward."""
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
                f"connected to {database_name!r}. "
                "Set DB_NAME=intellicarex_test before running this test."
            )
            # Isolate Admin safeguard tests from pre-existing Admin accounts.
        # These changes remain inside the outer transaction and are rolled back.
        lock_admin_membership_changes(db)

        existing_admins = db.execute(
            select(User).where(
                User.role == "Admin",
                User.is_active.is_(True),
            )
        ).scalars().all()

        for existing_admin in existing_admins:
            existing_admin.role = "Doctor"

        db.flush()

        yield db
    finally:
        db.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


def create_admin(db: Session) -> User:
    """Create a uniquely named Admin inside the test transaction."""
    suffix = uuid4().hex

    admin = User(
        username=f"test_admin_{suffix}",
        email=f"test_admin_{suffix}@example.test",
        full_name="Integration Test Admin",
        password_hash="integration-test-hash",
        role="Admin",
        is_active=True,
        hospital_id=None,
    )

    db.add(admin)
    db.flush()

    return admin


def test_postgres_prevents_demoting_last_active_admin(
    db_session: Session,
):
    """The final active Admin cannot be demoted."""
    admin = create_admin(db_session)
    db_session.flush()

    active_admin_count = db_session.execute(
        select(func.count())
        .select_from(User)
        .where(
            User.role == "Admin",
            User.is_active.is_(True),
        )
    ).scalar_one()

    assert active_admin_count == 1

    with pytest.raises(
        UserManagementError,
        match="last active Admin",
    ):
        update_user(
            db=db_session,
            user_id=admin.id,
            data=UserUpdateRequest(role="Doctor"),
            acting_user_id=uuid4(),
        )

    # Verify the failed operation did not demote the Admin.
    remaining_admin = db_session.get(User, admin.id)

    assert remaining_admin is not None
    assert remaining_admin.role == "Admin"
    assert remaining_admin.is_active is True


def test_postgres_allows_demoting_admin_when_another_remains(
    db_session: Session,
):
    """An Admin can be demoted when another active Admin remains."""
    admin_to_demote = create_admin(db_session)
    remaining_admin = create_admin(db_session)

    db_session.flush()

    result = update_user(
        db=db_session,
        user_id=admin_to_demote.id,
        data=UserUpdateRequest(role="Doctor"),
        acting_user_id=uuid4(),
    )

    assert result.role == "Doctor"
    assert result.is_active is True

    other_admin = db_session.get(User, remaining_admin.id)

    assert other_admin is not None
    assert other_admin.role == "Admin"
    assert other_admin.is_active is True

    active_admin_count = db_session.execute(
        select(func.count())
        .select_from(User)
        .where(
            User.role == "Admin",
            User.is_active.is_(True),
        )
    ).scalar_one()

    assert active_admin_count == 1


def test_postgres_prevents_deactivating_last_active_admin(
    db_session: Session,
):
    """The final active Admin cannot be deactivated."""
    admin = create_admin(db_session)
    db_session.flush()

    active_admin_count = db_session.execute(
        select(func.count())
        .select_from(User)
        .where(
            User.role == "Admin",
            User.is_active.is_(True),
        )
    ).scalar_one()

    assert active_admin_count == 1

    with pytest.raises(
        UserManagementError,
        match="last active Admin",
    ):
        update_user(
            db=db_session,
            user_id=admin.id,
            data=UserUpdateRequest(is_active=False),
            acting_user_id=uuid4(),
        )

    remaining_admin = db_session.get(User, admin.id)

    assert remaining_admin is not None
    assert remaining_admin.role == "Admin"
    assert remaining_admin.is_active is True
