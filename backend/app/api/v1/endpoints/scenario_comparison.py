
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.dependencies.rbac import require_roles
from app.schemas.scenario_comparison import (
    ScenarioComparisonRequest,
    ScenarioComparisonResponse,
)
from app.services.hospital_operations_service import (
    load_hospital_baseline,
)
from app.services.scenario_comparison_service import (
    compare_scenarios,
)

router = APIRouter(
    prefix="/scenario-comparison",
    tags=["Scenario Comparison"],
)


@router.post(
    "/compare",
    response_model=ScenarioComparisonResponse,
)
def compare_hospital_scenarios(
    request: ScenarioComparisonRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "HospitalAdmin")
    ),
):
    baseline = load_hospital_baseline(db, current_user)

    try:
        scenarios = [
            item.model_dump()
            for item in request.scenarios
        ]

        return compare_scenarios(
            scenarios=scenarios,
            baseline=baseline,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
