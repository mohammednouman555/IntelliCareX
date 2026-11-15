from pydantic import BaseModel


class FeatureImpact(BaseModel):
    feature: str
    value: float
    shap_value: float
    impact: str


class ForecastExplanation(BaseModel):
    date: str
    prediction: float
    base_value: float
    top_factors: list[FeatureImpact]


class ExplainabilitySummary(BaseModel):
    model: str
    target: str
    explanation_method: str
    feature_importance: list[FeatureImpact]


class ExplainabilityResponse(BaseModel):
    data_source: str
    summary: ExplainabilitySummary
    forecast_explanations: list[ForecastExplanation]