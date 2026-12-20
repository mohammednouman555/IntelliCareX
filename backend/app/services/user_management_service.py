from uuid import UUID



from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models.user import User
from app.db.models.department import Department
from app.db.models.staff import Staff
from app.schemas.auth import (
    ALLOWED_ROLES,
    UserCreateRequest,
    UserUpdateRequest,
)


class UserManagementError(Exception):
    """Raised when a user-management operation cannot be completed."""


def lock_admin_membership_changes(db: Session) -> None:
    """Serialize changes to Admin membership within PostgreSQL."""
    db.execute(
        select(
            func.pg_advisory_xact_lock(731204, 1)
        )
    )



def validate_staff_assignment(
    db: Session,
    role: str,
    staff_id: UUID | None,
    hospital_id: UUID | None,
) -> None:
    """Validate the User-to-Staff association."""

    if role != "Doctor":
        if staff_id is not None:
            raise UserManagementError(
                "Only Doctor accounts can be linked to Staff records"
            )
        return

    if staff_id is None:
        raise UserManagementError(
            "Doctor accounts require a linked Staff record"
        )

    if hospital_id is None:
        raise UserManagementError(
            "Doctor accounts require a hospital assignment"
        )

    statement = (
        select(Staff.role, Department.hospital_id)
        .join(Department, Staff.department_id == Department.id)
        .where(Staff.id == staff_id)
    )

    assignment = db.execute(statement).one_or_none()

    if assignment is None:
        raise UserManagementError(
            "Linked Staff record does not exist"
        )

    staff_role, staff_hospital_id = assignment

    if staff_role != "Doctor":
        raise UserManagementError(
            "Linked Staff record must have the Doctor role"
        )

    if staff_hospital_id != hospital_id:
        raise UserManagementError(
            "Doctor and linked Staff record must belong to the same hospital"
        )

def list_users(db: Session) -> list[User]:
    statement = select(User).order_by(User.created_at.desc())
    return list(db.execute(statement).scalars().all())


def get_user(db: Session, user_id: UUID) -> User:
    user = db.get(User, user_id)

    if user is None:
        raise UserManagementError("User not found")

    return user


def create_user(db: Session, data: UserCreateRequest) -> User:
    if data.role not in ALLOWED_ROLES:
        raise UserManagementError("Unsupported user role")
    validate_staff_assignment(
        db=db,
        role=data.role,
        staff_id=data.staff_id,
        hospital_id=data.hospital_id,
    )

    # Admin creation must coordinate with Admin demotion/deactivation.
    if data.role == "Admin":
        lock_admin_membership_changes(db)

    existing = db.execute(
        select(User).where(
            (User.username == data.username)
            | (User.email == str(data.email))
        )
    ).scalar_one_or_none()

    if existing is not None:
        if existing.username == data.username:
            raise UserManagementError("Username already exists")
        raise UserManagementError("Email already exists")

    user = User(
        username=data.username,
        email=str(data.email),
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role=data.role,
        hospital_id=data.hospital_id,
        staff_id=data.staff_id,
        is_active=True,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise UserManagementError(
            "Username, email, or hospital assignment is invalid"
        ) from exc

    return user


def update_user(
    db: Session,
    user_id: UUID,
    data: UserUpdateRequest,
    acting_user_id: UUID,
) -> User:
    changes = data.model_dump(exclude_unset=True)

    # Lock before loading the user whenever role or active status
    # could change. All such operations share the same lock.
    if "role" in changes or "is_active" in changes:
        lock_admin_membership_changes(db)

    user = get_user(db, user_id)

    if user.id == acting_user_id:
        if changes.get("is_active") is False:
            raise UserManagementError(
                "You cannot deactivate your own account"
            )

        if changes.get("role") not in (None, "Admin"):
            raise UserManagementError(
                "You cannot remove your own Admin role"
            )

    if changes.get("role") is not None:
        if changes["role"] not in ALLOWED_ROLES:
            raise UserManagementError("Unsupported user role")

    if "email" in changes and changes["email"] is not None:
        changes["email"] = str(changes["email"])

        duplicate = db.execute(
            select(User).where(
                User.email == changes["email"],
                User.id != user.id,
            )
        ).scalar_one_or_none()

        if duplicate is not None:
            raise UserManagementError("Email already exists")

    if "full_name" in changes and changes["full_name"] is None:
        raise UserManagementError("Full name cannot be null")

    if "role" in changes and changes["role"] is None:
        raise UserManagementError("Role cannot be null")

    if "is_active" in changes and changes["is_active"] is None:
        raise UserManagementError("Active status cannot be null")

    effective_role = changes.get("role", user.role)
    effective_staff_id = changes.get("staff_id", user.staff_id)
    effective_hospital_id = changes.get(
        "hospital_id",
        user.hospital_id,
    )

    validate_staff_assignment(
        db=db,
        role=effective_role,
        staff_id=effective_staff_id,
        hospital_id=effective_hospital_id,
    )
    # Prevent removing the final active Admin.
    removes_admin = (
        user.role == "Admin"
        and user.is_active
        and (
            changes.get("role", user.role) != "Admin"
            or changes.get("is_active", user.is_active) is False
        )
    )

    if removes_admin:
        active_admin_count = db.execute(
            select(func.count())
            .select_from(User)
            .where(
                User.role == "Admin",
                User.is_active.is_(True),
            )
        ).scalar_one()

        if active_admin_count <= 1:
            raise UserManagementError(
                "Cannot demote or deactivate the last active Admin"
            )

    for field, value in changes.items():
        setattr(user, field, value)

    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise UserManagementError(
            "The update violates a database constraint"
        ) from exc

    return user
