import type { Hospital } from './hospital'

export type SimulationStatus =
  | 'pending'
  | 'running'
  | 'paused'
  | 'completed'
  | 'failed'
  | 'stopped'

export type SimulationConfiguration = {
  id: string
  hospital_id: string
  name: string
  speed_multiplier: number
  duration_minutes: number
  settings: Record<string, unknown>
  is_active: boolean
  created_at: string
}

export type SimulationRun = {
  id: string
  configuration_id: string
  hospital_id: string
  status: SimulationStatus
  speed_multiplier: number
  duration_minutes: number
  simulated_time: string | null
  started_at: string | null
  finished_at: string | null
  events_generated: number
  error_message: string | null
  created_at: string
}

export type SimulationEvent = {
  id: string
  run_id: string
  hospital_id: string
  event_type: string
  idempotency_key: string
  payload: Record<string, unknown>
  status: string
  attempts: number
  scheduled_at: string
  claimed_at: string | null
  processed_at: string | null
  error_message: string | null
  created_at: string
}

export type SimulationEventAction = {
  id: string
  event_id: string
  hospital_id: string
  action: string
  actor_user_id: string | null
  reason: string
  failure_reason: string | null
  previous_attempts: number
  created_at: string
}

export type SimulationWorker = {
  worker_id: string
  hostname: string
  process_id: number
  status: string
  health_status: 'healthy' | 'inactive'
  started_at: string
  last_heartbeat_at: string
  last_successful_event_at: string | null
  last_successful_event_id: string | null
  current_event_id: string | null
  current_processing_started_at: string | null
  last_error: string | null
}

export type SimulationOverview = {
  hospital_id: string
  configurations: number
  active_runs: number
  paused_runs: number
  completed_runs: number
  stopped_runs: number
  failed_runs: number
  failed_events: number
  patient_arrivals: number
  emergency_arrivals: number
  appointments: number
  admissions: number
  discharges: number
  occupied_simulated_beds: number
  total_beds: number
  active_staff_shifts: number
  runs: SimulationRun[]
}

export type SimulationHospitalOverview = SimulationOverview & {
  hospital: Hospital
}
