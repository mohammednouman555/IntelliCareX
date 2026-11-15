from pydantic import BaseModel, Field


class DepartmentSimulation(BaseModel):
    department: str
    patients_arrived: int
    patients_completed: int
    average_wait_minutes: float
    average_queue_length: float
    resource_utilization_percentage: float


class DigitalTwinSummary(BaseModel):
    simulation_duration_hours: int
    total_patients_arrived: int
    total_patients_completed: int
    average_wait_minutes: float
    overall_resource_utilization_percentage: float


class DigitalTwinResponse(BaseModel):
    data_source: str
    simulation_engine: str
    summary: DigitalTwinSummary
    departments: list[DepartmentSimulation]


class ScenarioRequest(BaseModel):
    demand_change_percentage: float = Field(
        default=0,
        ge=-50,
        le=100,
    )

    doctor_change: int = Field(
        default=0,
        ge=-10,
        le=10,
    )

    nurse_change: int = Field(
        default=0,
        ge=-20,
        le=20,
    )

    simulation_duration_hours: int = Field(
        default=24,
        ge=6,
        le=72,
    )


class ScenarioResult(BaseModel):
    name: str
    value: float
    unit: str


class ScenarioWorkforceAllocation(BaseModel):
    department: str
    role: str
    forecast_demand: float
    required_staff: int
    available_pool: int
    allocated_staff: int
    shortage: int


class ScenarioWorkforceSummary(BaseModel):
    total_required_staff: int
    total_available_staff: int
    total_allocated_staff: int
    total_shortage: int


class ScenarioWorkforcePlan(BaseModel):
    summary: ScenarioWorkforceSummary
    allocations: list[ScenarioWorkforceAllocation]


class ScenarioRecommendation(BaseModel):
    priority: str
    title: str
    description: str
    department: str | None = None


class ScenarioDepartmentDiagnosis(BaseModel):
    department: str
    diagnosis: str
    severity: str
    staffing_shortage: int
    average_wait_minutes: float
    resource_utilization_percentage: float
    explanation: str
    recommended_action: str


class ScenarioDecisionAnalysis(BaseModel):
    risk_level: str
    risk_score: float
    explanation: str
    recommendations: list[ScenarioRecommendation]
    department_diagnoses: list[ScenarioDepartmentDiagnosis]


class ScenarioResponse(BaseModel):
    data_source: str
    simulation_engine: str
    scenario: ScenarioRequest
    summary: DigitalTwinSummary
    results: list[ScenarioResult]
    departments: list[DepartmentSimulation]
    decision_analysis: ScenarioDecisionAnalysis
    workforce_plan: ScenarioWorkforcePlan
