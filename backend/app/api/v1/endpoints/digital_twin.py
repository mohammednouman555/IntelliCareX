
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.dependencies.rbac import require_roles
from app.schemas.digital_twin import (
    DigitalTwinResponse,
    ScenarioRequest,
    ScenarioResponse,
)
from app.services.hospital_operations_service import (
    load_hospital_baseline,
)
from app.services.digital_twin_service import (
    run_digital_twin,
    run_scenario,
)

router = APIRouter(
    prefix="/digital-twin",
    tags=["Digital Twin"],
)


@router.get(
    "/simulate",
    response_model=DigitalTwinResponse,
)
def simulate_digital_twin(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "HospitalAdmin")
    ),
):
    baseline = load_hospital_baseline(db, current_user)
    return run_digital_twin(baseline=baseline)


@router.post(
    "/scenario",
    response_model=ScenarioResponse,
)
def simulate_scenario(
    scenario: ScenarioRequest,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles("Admin", "HospitalAdmin")
    ),
):
    baseline = load_hospital_baseline(db, current_user)

    return run_scenario(
        baseline=baseline,
        demand_change_percentage=scenario.demand_change_percentage,
        doctor_change=scenario.doctor_change,
        nurse_change=scenario.nurse_change,
        simulation_duration_hours=(
            scenario.simulation_duration_hours
        ),
    )
