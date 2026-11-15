
export type WorkforceAllocation = {
  department: string
  role: string
  forecast_demand: number
  required_staff: number
  available_pool: number
  allocated_staff: number
  shortage: number
  hospital_id?: string | null
  hospital_name?: string | null
  hospital_city?: string | null
}

export type WorkforceSummary = {
  total_required_staff: number
  total_allocated_staff: number
  total_shortage: number
  optimization_status: string
}

export type HospitalWorkforceResult = {
  hospital_id: string
  hospital_name: string
  hospital_city: string | null
  summary: WorkforceSummary
  allocations: WorkforceAllocation[]
}

export type ExcludedWorkforceDepartment = {
  department: string
  department_id: string
  reason: string
}

export type WorkforceOptimizationResponse = {
  data_source: string
  summary: WorkforceSummary
  allocations: WorkforceAllocation[]
  hospitals: HospitalWorkforceResult[]
  excluded_departments: ExcludedWorkforceDepartment[]
}
