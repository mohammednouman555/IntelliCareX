export type PressureSeverity = 'high' | 'medium' | 'low' | 'unknown'

export type NetworkAssessmentListItem = {
  id: string
  created_at: string
  data_as_of: string
  scope_size: number
  hospital_names: string[]
  high_pressure_hospitals: number
  medium_pressure_hospitals: number
  recommendation_count: number
}

export type DepartmentPressure = {
  department_id: string
  name: string
  code: string
  configured_capacity: number
  total_beds: number
  available_beds: number
  occupied_beds: number
  other_bed_states: number
  active_admissions: number
  active_staff: number
  active_staff_by_role: Record<string, number>
  upcoming_scheduled_appointments: number
  department_capacity_remaining: number
  potential_receiving_beds: number
  occupancy_percentage: number | null
  capacity_utilization_percentage: number | null
  bed_admission_consistent: boolean | null
  pressure_severity: PressureSeverity
  decision_support: {
    department: string
    forecast_demand: number
    staffing_shortage: number
    average_wait_minutes: number
    resource_utilization_percentage: number
    risk_level: string
  } | null
}

export type HospitalSurgeAssessment = {
  hospital_id: string
  name: string
  city: string
  as_of: string
  current: {
    total_beds: number
    available_beds: number
    occupied_beds: number
    other_bed_states: number
    active_admissions: number
    configured_department_capacity: number
    department_capacity_remaining: number
    potential_receiving_beds: number
    active_staff: number
    recent_patient_registrations_24h: number
    bed_admission_consistent: boolean | null
    occupancy_percentage: number | null
  }
  departments: DepartmentPressure[]
  observed_pressure_severity: PressureSeverity
  model_pressure_severity: PressureSeverity
  overall_pressure_severity: PressureSeverity
  pressure_thresholds: {
    high_occupancy_percent: number
    medium_occupancy_percent: number
  }
  risk_signals: Array<{
    type: string
    severity: PressureSeverity
    description: string
  }>
  forecast: {
    status: string
    horizon_days: number | null
    period_start: string | null
    period_end: string | null
    forecast_patient_registrations: number | null
    model_pressure_signal: string
    uncertainty: string | null
    reason?: string
    allocation_method?: string
    history_coverage_days: number
    historical_trend: {
      status: string
      direction: string
      comparison_days: number
      previous_period_daily_average: number | null
      recent_period_daily_average: number | null
      change_percent: number | null
    }
    recent_historical_points: Array<{
      date: string
      actual: number | null
      forecast: number | null
    }>
    daily_forecast_points: Array<{
      date: string
      actual: number | null
      forecast: number | null
    }>
  }
  decision_support: {
    data_source: string
    forecast_horizon_days: number
    forecast_period_start: string | null
    forecast_period_end: string | null
    overall_status: string
    summary: Array<{
      name: string
      value: number
      unit: string
      status: string
    }>
    recommendations: Array<{
      priority: string
      title: string
      description: string
      department: string | null
    }>
    departments: NonNullable<DepartmentPressure['decision_support']>[]
    unassigned_forecast_patients: number
    forecast_allocation_method: string
    explainability_model: string
    explainability_method: string
    explainability_feature_importance: Array<{
      feature: string
      value: number
      shap_value: number
      impact: string
    }>
    explainability_forecast_explanations: Array<{
      date: string
      prediction: number
      base_value: number
      top_factors: Array<{
        feature: string
        value: number
        shap_value: number
        impact: string
      }>
    }>
    patient_registration_history: Array<{
      date: string
      actual: number | null
      forecast: number | null
    }>
    patient_registration_forecast: Array<{
      date: string
      actual: number | null
      forecast: number | null
    }>
  } | null
  ai_status: {
    decision_support: string
    forecast: string
    scenario_comparison: string
    explainability: string
    unavailable_reasons: Array<{ module: string; reason: string }>
  }
  scenario_comparison: {
    status?: string
    reason?: string
    data_source?: string
    best_scenario?: string
    worst_scenario?: string
    assumptions?: string[]
    scenarios?: Array<{
      scenario_name: string
      demand_change_percentage: number
      doctor_change: number
      nurse_change: number
      patients_arrived: number
      patients_completed: number
      average_wait_minutes: number
      resource_utilization_percentage: number
      staffing_shortage: number
      risk_level: string
      risk_score: number
    }>
  }
  simulation: {
    status: string
    reason?: string
    run_id?: string
    simulated_time?: string | null
    speed_multiplier?: number
    patients?: { total: number; emergency_status_records: number }
    admissions?: { active: number; discharged: number }
    beds?: { total: number; occupied: number; available: number }
    appointments?: { total: number; checked_in: number }
    staff_on_duty?: number
    occupancy_percentage?: number | null
    pressure_severity: PressureSeverity
    data_source?: string
  }
  provenance: Record<string, string>
}

export type SupportOption = {
  hospital_id: string
  hospital_name: string
  city: string
  potential_receiving_beds: number
  available_physical_beds: number
  active_staff_count: number
  matching_department_labels: string[]
  clinical_compatibility: string
  verified_receiving_capacity: number
  score: number
  score_components: Record<string, number>
  weights: Record<string, number>
  ranking_method: string
  limitations: string[]
}

export type RecoveryTriggerSource =
  | 'operational'
  | 'model'
  | 'combined'
  | 'unknown'

export type SurgeRecommendation = {
  id: string
  assessment_id: string
  category: string
  severity: PressureSeverity
  status:
    | 'generated'
    | 'under_review'
    | 'approved'
    | 'rejected'
    | 'monitoring'
    | 'resolved'
    | 'cancelled'
  title: string
  explanation: string
  payload: {
    target_hospital_id: string
    target_hospital_name: string
    trigger_source?: RecoveryTriggerSource
    baseline_observed_pressure_severity: PressureSeverity
    baseline_model_pressure_severity?: PressureSeverity
    recovery_policy?: {
      required_observations: number
      minimum_interval_seconds: number
    }
    pressure_thresholds: {
      high_occupancy_percent: number
      medium_occupancy_percent: number
    }
    evidence: Record<string, unknown>
    potential_support_options: SupportOption[]
    expected_benefits: string[]
    risks_and_constraints: string[]
    alternative_strategies: string[]
    human_review_required: boolean
    execution_status: string
  }
  version: number
  created_at: string
  updated_at: string
}

export type NetworkSurgeReport = {
  data_as_of: string
  scope: {
    hospital_ids: string[]
    hospital_count: number
    coordination_weights: Record<string, number>
    pressure_thresholds: {
      high_occupancy_percent: number
      medium_occupancy_percent: number
    }
    ranking_method: string
  }
  summary: {
    hospital_count: number
    high_pressure_hospitals: number
    medium_pressure_hospitals: number
    low_pressure_hospitals: number
    unknown_pressure_hospitals: number
    network_capacity: Record<string, number>
    recommendation_count: number
  }
  hospitals: HospitalSurgeAssessment[]
  scenario_inputs: Array<{
    name: string
    demand_change_percentage: number
    doctor_change: number
    nurse_change: number
    simulation_duration_hours: number
  }>
  limitations: string[]
}

export type NetworkSurgeAssessmentResponse = {
  id: string
  created_at: string
  data_as_of: string
  report: NetworkSurgeReport
  recommendations: SurgeRecommendation[]
}

export type NetworkAssessmentListResponse = {
  items: NetworkAssessmentListItem[]
  total: number
  limit: number
  offset: number
}

export type NetworkRecommendationListResponse = {
  items: SurgeRecommendation[]
  total: number
  limit: number
  offset: number
}

export type LifecycleDecision = {
  id: string
  actor_user_id: string | null
  action: string
  reason: string
  created_at: string
}

export type RecoverySnapshot = {
  id: string
  captured_by: string | null
  source: 'operational' | 'model' | 'combined' | 'simulation'
  recovery_state: string
  metrics: Record<string, unknown>
  comparison: {
    baseline_severity: string
    current_severity: string
    recovery_state: string
    qualifies?: boolean
    reason?: string
    sources?: Record<
      string,
      {
        baseline_severity: string
        current_severity: string
        recovery_state: string
        qualifies: boolean
      }
    >
    note: string | null
    interpretation: string
  }
  created_at: string
}

export type RecoveryEligibility = {
  status: 'pending' | 'verified' | 'unavailable'
  trigger_source: RecoveryTriggerSource
  evidence_source: string
  qualifying_observations: number
  required_observations: number
  minimum_interval_seconds: number
  next_eligible_at: string | null
  reason: string
}

export type RecommendationLifecycleResponse = {
  recommendation: SurgeRecommendation
  resolution_eligible: boolean
  recovery_eligibility: RecoveryEligibility
  decisions: LifecycleDecision[]
  recovery_snapshots: RecoverySnapshot[]
}

export type NetworkAssessmentCreate = {
  idempotency_key: string
  hospital_ids?: string[]
  scenarios?: Array<{
    name: string
    demand_change_percentage: number
    doctor_change: number
    nurse_change: number
    simulation_duration_hours: number
  }>
  coordination_weights?: {
    capacity: number
    department_label_match: number
    workforce_signal: number
  }
  pressure_thresholds?: {
    high_occupancy_percent: number
    medium_occupancy_percent: number
  }
}
