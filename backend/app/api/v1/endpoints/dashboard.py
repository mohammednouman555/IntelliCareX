from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.dashboard import DashboardSummary
from app.services.dashboard_service import get_dashboard_summary

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


@router.get(
    "/summary",
    response_model=DashboardSummary,
)
def dashboard_summary(
    start_at: datetime | None = Query(
        default=None,
        description="Inclusive timezone-aware start; required with end_at.",
    ),
    end_at: datetime | None = Query(
        default=None,
        description="Exclusive timezone-aware end; required with start_at.",
    ),
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
            "Nurse",
            "Receptionist",
        )
    ),
):
    """Filter patient registrations and appointments; inventory stays current."""
    return get_dashboard_summary(
        db,
        current_user,
        start_at=start_at,
        end_at=end_at,
    )