from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.models.user import User
from app.db.session import get_db
from app.services.data_refresh_service import refresh_operational_data

router = APIRouter(prefix="/data", tags=["Data Management"])


@router.post("/refresh")
def refresh_data(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("Admin", "HospitalAdmin")),
) -> dict:
    try:
        return refresh_operational_data(db, force=True)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Data refresh could not be completed: {exc}",
        ) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Data refresh failed. No changes were committed.",
        ) from exc
