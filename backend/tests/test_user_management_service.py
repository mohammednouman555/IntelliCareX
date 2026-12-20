from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.schemas.auth import UserUpdateRequest
from app.services.user_management_service import (
    UserManagementError,
    update_user,
    validate_staff_assignment,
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
        staff_id=None,
    )


def make_doctor(hospital_id=None, staff_id=None):
    return SimpleNamespace(
        id=uuid4(),
        username="test_doctor",
        email="test_doctor@example.com",
        full_name="Test Doctor",
        role="Doctor",
        is_active=True,
        hospital_id=hospital_id or uuid4(),
        staff_id=staff_id or uuid4(),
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
            data=UserUpdateRequest(role="HospitalAdmin"),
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
        data=UserUpdateRequest(role="HospitalAdmin"),
        acting_user_id=uuid4(),
    )

    assert result.role == "HospitalAdmin"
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


def test_doctor_requires_staff_assignment():
    db = MagicMock()

    with pytest.raises(
        UserManagementError,
        match="Doctor accounts require a linked Staff record",
    ):
        validate_staff_assignment(
            db=db,
            role="Doctor",
            staff_id=None,
            hospital_id=uuid4(),
        )

    db.execute.assert_not_called()


def test_doctor_requires_hospital_assignment():
    db = MagicMock()

    with pytest.raises(
        UserManagementError,
        match="Doctor accounts require a hospital assignment",
    ):
        validate_staff_assignment(
            db=db,
            role="Doctor",
            staff_id=uuid4(),
            hospital_id=None,
        )

    db.execute.assert_not_called()


def test_non_doctor_cannot_be_linked_to_staff():
    db = MagicMock()

    with pytest.raises(
        UserManagementError,
        match="Only Doctor accounts can be linked to Staff records",
    ):
        validate_staff_assignment(
            db=db,
            role="Nurse",
            staff_id=uuid4(),
            hospital_id=uuid4(),
        )

    db.execute.assert_not_called()


def test_doctor_rejects_nonexistent_staff_record():
    db = MagicMock()
    db.execute.return_value.one_or_none.return_value = None

    with pytest.raises(
        UserManagementError,
        match="Linked Staff record does not exist",
    ):
        validate_staff_assignment(
            db=db,
            role="Doctor",
            staff_id=uuid4(),
            hospital_id=uuid4(),
        )


def test_doctor_requires_staff_record_with_doctor_role():
    db = MagicMock()
    db.execute.return_value.one_or_none.return_value = (
        "Nurse",
        uuid4(),
    )

    with pytest.raises(
        UserManagementError,
        match="Linked Staff record must have the Doctor role",
    ):
        validate_staff_assignment(
            db=db,
            role="Doctor",
            staff_id=uuid4(),
            hospital_id=uuid4(),
        )


def test_doctor_and_staff_must_belong_to_same_hospital():
    db = MagicMock()
    db.execute.return_value.one_or_none.return_value = (
        "Doctor",
        uuid4(),
    )

    with pytest.raises(
        UserManagementError,
        match="Doctor and linked Staff record must belong to the same hospital",
    ):
        validate_staff_assignment(
            db=db,
            role="Doctor",
            staff_id=uuid4(),
            hospital_id=uuid4(),
        )


def test_valid_doctor_staff_assignment_is_accepted():
    db = MagicMock()
    hospital_id = uuid4()

    db.execute.return_value.one_or_none.return_value = (
        "Doctor",
        hospital_id,
    )

    validate_staff_assignment(
        db=db,
        role="Doctor",
        staff_id=uuid4(),
        hospital_id=hospital_id,
    )

    db.execute.assert_called_once()


def test_doctor_unrelated_update_preserves_staff_assignment():
    db = MagicMock()
    hospital_id = uuid4()
    staff_id = uuid4()
    doctor = make_doctor(hospital_id, staff_id)

    db.get.return_value = doctor
    db.execute.return_value.one_or_none.return_value = (
        "Doctor",
        hospital_id,
    )

    result = update_user(
        db=db,
        user_id=doctor.id,
        data=UserUpdateRequest(full_name="Updated Doctor"),
        acting_user_id=uuid4(),
    )

    assert result.full_name == "Updated Doctor"
    assert result.hospital_id == hospital_id
    assert result.staff_id == staff_id
    db.commit.assert_called_once()


def test_doctor_can_be_reassigned_to_valid_staff():
    db = MagicMock()
    hospital_id = uuid4()
    old_staff_id = uuid4()
    new_staff_id = uuid4()
    doctor = make_doctor(hospital_id, old_staff_id)

    db.get.return_value = doctor
    db.execute.return_value.one_or_none.return_value = (
        "Doctor",
        hospital_id,
    )

    result = update_user(
        db=db,
        user_id=doctor.id,
        data=UserUpdateRequest(staff_id=new_staff_id),
        acting_user_id=uuid4(),
    )

    assert result.staff_id == new_staff_id
    assert result.hospital_id == hospital_id
    db.commit.assert_called_once()


def test_doctor_hospital_change_rejects_mismatched_staff():
    db = MagicMock()
    hospital_id = uuid4()
    another_hospital_id = uuid4()
    staff_id = uuid4()
    doctor = make_doctor(hospital_id, staff_id)

    db.get.return_value = doctor
    db.execute.return_value.one_or_none.return_value = (
        "Doctor",
        hospital_id,
    )

    with pytest.raises(
        UserManagementError,
        match="Doctor and linked Staff record must belong to the same hospital",
    ):
        update_user(
            db=db,
            user_id=doctor.id,
            data=UserUpdateRequest(hospital_id=another_hospital_id),
            acting_user_id=uuid4(),
        )

    assert doctor.hospital_id == hospital_id
    assert doctor.staff_id == staff_id
    db.commit.assert_not_called()


def test_doctor_cannot_remove_staff_assignment():
    db = MagicMock()
    doctor = make_doctor()

    db.get.return_value = doctor

    with pytest.raises(
        UserManagementError,
        match="Doctor accounts require a linked Staff record",
    ):
        update_user(
            db=db,
            user_id=doctor.id,
            data=UserUpdateRequest(staff_id=None),
            acting_user_id=uuid4(),
        )

    assert doctor.staff_id is not None
    db.commit.assert_not_called()