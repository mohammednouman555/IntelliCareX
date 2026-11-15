from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.schemas.auth import UserUpdateRequest
from app.services.user_management_service import (
    UserManagementError,
    update_user,
)


def make_admin():
    return SimpleNamespace(
        id=uuid4(),
        username="test_admin",
        email="test_admin@example.com",
        full_name="Test Admin",
        role="Admin",
        is_active=True,
        hospital_id=None,
    )


def test_cannot_demote_last_active_admin():
    """Reject demotion when only one active Admin remains."""
    db = MagicMock()
    admin = make_admin()

    db.get.return_value = admin
    db.execute.return_value.scalar_one.return_value = 1

    with pytest.raises(
        UserManagementError,
        match="last active Admin",
    ):
        update_user(
            db=db,
            user_id=admin.id,
            data=UserUpdateRequest(role="Doctor"),
            acting_user_id=uuid4(),
        )

    assert admin.role == "Admin"
    assert admin.is_active is True
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_can_demote_admin_when_another_admin_remains():
    """Allow demotion when two active Admins exist."""
    db = MagicMock()
    admin = make_admin()

    db.get.return_value = admin
    db.execute.return_value.scalar_one.return_value = 2

    result = update_user(
        db=db,
        user_id=admin.id,
        data=UserUpdateRequest(role="Doctor"),
        acting_user_id=uuid4(),
    )

    assert result.role == "Doctor"
    assert result.is_active is True
    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(admin)


def test_admin_cannot_deactivate_own_account():
    """Prevent an Admin from deactivating their own account."""
    db = MagicMock()
    admin = make_admin()

    db.get.return_value = admin

    with pytest.raises(
        UserManagementError,
        match="cannot deactivate your own account",
    ):
        update_user(
            db=db,
            user_id=admin.id,
            data=UserUpdateRequest(is_active=False),
            acting_user_id=admin.id,
        )

    assert admin.is_active is True
    db.commit.assert_not_called()


def test_admin_cannot_remove_own_admin_role():
    """Prevent an Admin from removing their own Admin role."""
    db = MagicMock()
    admin = make_admin()

    db.get.return_value = admin

    with pytest.raises(
        UserManagementError,
        match="cannot remove your own Admin role",
    ):
        update_user(
            db=db,
            user_id=admin.id,
            data=UserUpdateRequest(role="Doctor"),
            acting_user_id=admin.id,
        )

    assert admin.role == "Admin"
    db.commit.assert_not_called()
