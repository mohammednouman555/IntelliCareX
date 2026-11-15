from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, verify_password
from app.db.models.user import User


class AuthenticationError(Exception):
    pass


def authenticate_user(
    db: Session,
    username: str,
    password: str,
) -> User:
    statement = select(User).where(User.username == username)

    user = db.execute(statement).scalar_one_or_none()

    if user is None:
        raise AuthenticationError("Invalid username or password")

    if not user.is_active:
        raise AuthenticationError("User account is inactive")

    if not verify_password(password, user.password_hash):
        raise AuthenticationError("Invalid username or password")

    return user


def create_user_access_token(user: User) -> str:
    return create_access_token(
        subject=str(user.id),
        role=user.role,
    )