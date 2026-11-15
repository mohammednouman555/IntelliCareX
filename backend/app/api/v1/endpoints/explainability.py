
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.explainability import ExplainabilityResponse
from app.services.explainability_service import (
    get_demand_explanations,
)

router = APIRouter(
    prefix="/explainability",
    tags=["Explainable AI"],
)


@router.get(
    "/demand",
    response_model=ExplainabilityResponse,
)
def demand_explainability(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
        )
    ),
):
    return get_demand_explanations(db, current_user)
