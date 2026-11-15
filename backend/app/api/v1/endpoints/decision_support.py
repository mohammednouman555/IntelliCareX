
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.rbac import require_roles
from app.db.session import get_db
from app.schemas.decision_support import (
    DecisionSupportResponse,
)
from app.services.decision_support_service import (
    get_decision_support,
)


router = APIRouter(
    prefix="/decision-support",
    tags=["Decision Support"],
)


@router.get(
    "/overview",
    response_model=DecisionSupportResponse,
)
def decision_support_overview(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(
            "Admin",
            "HospitalAdmin",
            "Doctor",
        )
    ),
):
    return get_decision_support(
        db=db,
        current_user=current_user,
    )
