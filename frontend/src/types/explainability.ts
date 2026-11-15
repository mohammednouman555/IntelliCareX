export type FeatureImpact = {
  feature: string
  value: number
  shap_value: number
  impact: string
}

export type ForecastExplanation = {
  date: string
  prediction: number
  base_value: number
  top_factors: FeatureImpact[]
}

export type ExplainabilitySummary = {
  model: string
  target: string
  explanation_method: string
  feature_importance: FeatureImpact[]
}

export type ExplainabilityResponse = {
  data_source: string
  summary: ExplainabilitySummary
  forecast_explanations: ForecastExplanation[]
}