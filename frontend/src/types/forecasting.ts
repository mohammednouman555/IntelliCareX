export type ForecastPoint = {
  date: string
  actual: number | null
  forecast: number | null
}

export type DepartmentForecast = {
  department: string
  forecast: number
}

export type MetricForecastStatus = {
  status: 'available' | 'insufficient_history'
  message: string | null
}

export type DemandForecastResponse = {
  data_source: string
  forecast_horizon_days: number

  historical_data: ForecastPoint[]
  forecast_data: ForecastPoint[]

  total_forecast_patients: number | null
  total_forecast_appointments: number | null
  total_forecast_admissions: number | null

  metric_status: Record<
    'patients' | 'appointments' | 'admissions',
    MetricForecastStatus
  >

  department_forecasts: DepartmentForecast[]
}