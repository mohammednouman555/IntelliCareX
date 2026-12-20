from pydantic import BaseModel, Field

from app.schemas.explainability import FeatureImpact, ForecastExplanation
from app.schemas.forecasting import ForecastPoint


class DecisionMetric(BaseModel):
    name: str
    value: float
    unit: str
    status: str


class DecisionRecommendation(BaseModel):
    priority: str
    title: str
    description: str
    department: str | None = None


class DepartmentDecision(BaseModel):
    department: str
    forecast_demand: float
    staffing_shortage: int
    average_wait_minutes: float
    resource_utilization_percentage: float
    risk_level: str


class DecisionSupportResponse(BaseModel):
    data_source: str
    overall_status: str
    summary: list[DecisionMetric]
    recommendations: list[DecisionRecommendation]
    departments: list[DepartmentDecision]
    explainability_model: str
    explainability_method: str
    explainability_feature_importance: list[FeatureImpact] = Field(
        default_factory=list
    )
    explainability_forecast_explanations: list[ForecastExplanation] = Field(
        default_factory=list
    )
    patient_registration_history: list[ForecastPoint] = Field(
        default_factory=list
    )
    patient_registration_forecast: list[ForecastPoint] = Field(
        default_factory=list
    )

    # Preserve forecast-period metadata returned by the decision-support service.
    forecast_horizon_days: int = 0
    forecast_period_start: str | None = None
    forecast_period_end: str | None = None
    unassigned_forecast_patients: float = 0.0
    forecast_allocation_method: str = ""
