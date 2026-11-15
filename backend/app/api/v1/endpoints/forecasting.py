
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.forecasting import DemandForecastResponse
from app.services.forecasting_service import get_demand_forecast

router = APIRouter(
    prefix="/forecasting",
    tags=["Demand Forecasting"],
)


@router.get("/demand", response_model=DemandForecastResponse)
def demand_forecast(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Admin", "HospitalAdmin")),
):
    return get_demand_forecast(db, current_user)
