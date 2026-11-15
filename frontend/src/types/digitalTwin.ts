export type DepartmentSimulation = {
  department: string
  patients_arrived: number
  patients_completed: number
  average_wait_minutes: number
  average_queue_length: number
  resource_utilization_percentage: number
}

export type DigitalTwinSummary = {
  simulation_duration_hours: number
  total_patients_arrived: number
  total_patients_completed: number
  average_wait_minutes: number
  overall_resource_utilization_percentage: number
}

export type SimulationAssumptions = {
  service_minutes_per_patient?: number | null
  service_time_basis?: string
  arrival_rate_basis?: string
  resource_basis?: string
}

export type DigitalTwinResponse = {
  data_source: string
  simulation_engine: string
  simulation_assumptions?: SimulationAssumptions
  summary: DigitalTwinSummary
  departments: DepartmentSimulation[]
}

export type ScenarioRequest = {
  demand_change_percentage: number
  doctor_change: number
  nurse_change: number
  simulation_duration_hours: number
}

export type ScenarioResult = {
  name: string
  value: number
  unit: string
}

export type ScenarioRecommendation = {
  priority: string
  title: string
  description: string
  department: string | null
}

export type ScenarioDecisionAnalysis = {
  risk_level: string
  risk_score: number
  explanation: string
  recommendations: ScenarioRecommendation[]
  department_diagnoses: ScenarioDepartmentDiagnosis[]
}

export type ScenarioResponse = {
  data_source: string
  simulation_engine: string
  scenario: ScenarioRequest
  summary: DigitalTwinSummary
  results: ScenarioResult[]
  departments: DepartmentSimulation[]
  decision_analysis: ScenarioDecisionAnalysis
  workforce_plan: ScenarioWorkforcePlan
}

export type ScenarioWorkforceAllocation = {
  department: string
  role: string
  forecast_demand: number
  required_staff: number
  available_pool: number
  allocated_staff: number
  shortage: number
}

export type ScenarioWorkforceSummary = {
  total_required_staff: number
  total_available_staff: number
  total_allocated_staff: number
  total_shortage: number
}

export type ScenarioWorkforcePlan = {
  summary: ScenarioWorkforceSummary
  allocations: ScenarioWorkforceAllocation[]
}

export type ScenarioDepartmentDiagnosis = {
  department: string
  diagnosis: string
  severity: string
  staffing_shortage: number
  average_wait_minutes: number
  resource_utilization_percentage: number
  explanation: string
  recommended_action: string
}