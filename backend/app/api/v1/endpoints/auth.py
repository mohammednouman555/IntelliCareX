from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.rbac import require_roles
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services.auth_service import (
    AuthenticationError,
    authenticate_user,
    create_user_access_token,
)
from app.services.data_refresh_service import refresh_operational_data
from app.services.user_management_service import (
    UserManagementError,
    create_user,
    get_user,
    list_users,
    update_user,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/login",
    response_model=LoginResponse,
)
def login(
    login_data: LoginRequest,
    db: Session = Depends(get_db),
) -> LoginResponse:
    try:
        user = authenticate_user(
            db=db,
            username=login_data.username,
            password=login_data.password,
        )
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # Keep sign-in available even if the operational refresh encounters a data issue.
    # The manual UI refresh endpoint reports any such issue to an administrator.
    if str(user.role).casefold() in {"admin", "hospitaladmin"}:
        try:
            refresh_operational_data(db, force=False)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Automatic data refresh failed after login")

    access_token = create_user_access_token(user)

    return LoginResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
    )


@router.get(
    "/me",
    response_model=UserResponse,
)
def get_me(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.get("/admin-test")
def admin_test(
    current_user: User = Depends(require_roles("Admin")),
) -> dict:
    return {
        "message": "Admin access granted",
        "username": current_user.username,
        "role": current_user.role,
    }


@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_managed_user(
    data: UserCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("Admin")),
) -> UserResponse:
    try:
        user = create_user(db, data)
        return UserResponse.model_validate(user)
    except UserManagementError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get(
    "/users",
    response_model=list[UserResponse],
)
def get_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("Admin")),
) -> list[UserResponse]:
    return [
        UserResponse.model_validate(user)
        for user in list_users(db)
    ]


@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
)
def get_managed_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("Admin")),
) -> UserResponse:
    try:
        user = get_user(db, user_id)
        return UserResponse.model_validate(user)
    except UserManagementError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.patch(
    "/users/{user_id}",
    response_model=UserResponse,
)
def update_managed_user(
    user_id: UUID,
    data: UserUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("Admin")),
) -> UserResponse:
    try:
        user = update_user(
            db=db,
            user_id=user_id,
            data=data,
            acting_user_id=current_user.id,
        )
        return UserResponse.model_validate(user)
    except UserManagementError as exc:
        error_status = (
            status.HTTP_404_NOT_FOUND
            if str(exc) == "User not found"
            else status.HTTP_409_CONFLICT
        )
        raise HTTPException(
            status_code=error_status,
            detail=str(exc),
        ) from exc
