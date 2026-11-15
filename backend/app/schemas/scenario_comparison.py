from pydantic import BaseModel, Field


class ScenarioComparisonRequestItem(BaseModel):
    name: str
    demand_change_percentage: float
    doctor_change: int
    nurse_change: int
    simulation_duration_hours: int = Field(
        default=24,
        ge=1,
        le=168,
    )


class ScenarioComparisonRequest(BaseModel):
    scenarios: list[ScenarioComparisonRequestItem]


class ScenarioComparisonMetric(BaseModel):
    scenario_name: str
    demand_change_percentage: float
    doctor_change: int
    nurse_change: int
    patients_arrived: int
    patients_completed: int
    average_wait_minutes: float
    resource_utilization_percentage: float
    staffing_shortage: int
    risk_level: str
    risk_score: float


class ScenarioComparisonResponse(BaseModel):
    data_source: str
    scenarios: list[ScenarioComparisonMetric]
    best_scenario: str
    worst_scenario: str