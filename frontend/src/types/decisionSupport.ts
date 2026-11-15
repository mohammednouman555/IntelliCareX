export type DecisionMetric = {
  name: string
  value: number
  unit: string
  status: string
}

export type DecisionRecommendation = {
  priority: string
  title: string
  description: string
  department: string | null
}

export type DepartmentDecision = {
  department: string
  forecast_demand: number
  staffing_shortage: number
  average_wait_minutes: number
  resource_utilization_percentage: number
  risk_level: string
}

export type DecisionSupportResponse = {
  data_source: string
  overall_status: string
  summary: DecisionMetric[]
  recommendations: DecisionRecommendation[]
  departments: DepartmentDecision[]
  forecast_horizon_days?: number
  forecast_period_start?: string | null
  forecast_period_end?: string | null
  unassigned_forecast_patients?: number
  forecast_allocation_method?: string
  explainability_model: string
  explainability_method: string
}