
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.dependencies.rbac import require_roles
from app.schemas.workforce import WorkforceOptimizationResponse
from app.services.workforce_service import optimize_workforce

router = APIRouter(
    prefix="/workforce",
    tags=["Workforce Optimization"],
)


@router.get(
    "/optimize",
    response_model=WorkforceOptimizationResponse,
)
def workforce_optimization(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "HospitalAdmin")
    ),
):
    return optimize_workforce(
        db=db,
        current_user=current_user,
    )
