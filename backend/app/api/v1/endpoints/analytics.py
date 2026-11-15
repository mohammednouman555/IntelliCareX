from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.analytics import AnalyticsOverview
from app.services.analytics_service import get_analytics_overview


router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
)


@router.get(
    "/overview",
    response_model=AnalyticsOverview,
)
def analytics_overview(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
            "Nurse",
        )
    ),
):
    return get_analytics_overview(db, current_user)