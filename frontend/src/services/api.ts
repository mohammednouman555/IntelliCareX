import { getAccessToken, clearAccessToken } from './auth'

import type {

  Patient,

  PatientInput,

  Department,

  DepartmentInput,

  Staff,

  StaffInput,

  Bed,

  BedInput,

  Appointment,

  AppointmentInput,

  Admission,

  AdmissionInput,

  DashboardSummary,

  Hospital,

} from '../types/hospital'

import type { AnalyticsOverview } from '../types/analytics'

import type { DemandForecastResponse } from '../types/forecasting'

import type { WorkforceOptimizationResponse } from '../types/workforce'

import type { ExplainabilityResponse } from '../types/explainability'

import type { DigitalTwinResponse, ScenarioResponse } from '../types/digitalTwin'

import type { DecisionSupportResponse } from '../types/decisionSupport'

import type {

  ScenarioComparisonRequestItem,

  ScenarioComparisonResponse,

} from '../types/scenarioComparison'

import type { CyberResilienceResponse } from '../types/cyberResilience'
import type {
  SimulationConfiguration,
  SimulationEvent,
  SimulationEventAction,
  SimulationOverview,
  SimulationRun,
  SimulationWorker,
} from '../types/simulation'
import type {
  NetworkAssessmentCreate,
  NetworkAssessmentListResponse,
  NetworkRecommendationListResponse,
  NetworkSurgeAssessmentResponse,
  RecommendationLifecycleResponse,
} from '../types/surgeResilience'


export type ResourceApiRecord = {
  id: string
  hospital_id: string
  name: string
  category: string
  quantity: number
  unit: string
  location: string
  status: string
  notes: string | null
  created_at: string
  updated_at: string
}

export type ResourceApiInput = {
  name: string
  category: string
  quantity: number
  unit: string
  location: string
  status: string
  notes: string | null
  hospital_id?: string
}

const API_BASE_URL =

  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

const API_V1_URL = `${API_BASE_URL}/api/v1`

type ApiErrorResponse = {

  error?: {

    code?: string

    message?: string

  }

  detail?: string

}

async function request<T>(

  path: string,

  options: RequestInit = {},

): Promise<T> {

  let response: Response

  try {

    const token = getAccessToken()

    response = await fetch(`${API_V1_URL}${path}`, {

      ...options,

      headers: {

        'Content-Type': 'application/json',

        ...(token ? { Authorization: `Bearer ${token}` } : {}),

        ...options.headers,

      },

    })

  } catch {

    throw new Error(

      'Cannot connect to IntelliCareX API. Make sure the backend server is running.',

    )

  }

  if (response.status === 401) {

    clearAccessToken()

  }

  if (!response.ok) {

    let message = `Request failed (${response.status}).`

    try {

      const body = (await response.json()) as ApiErrorResponse

      if (body.error?.message) {

        message = body.error.message

      } else if (typeof body.detail === 'string') {

        message = body.detail

      }

    } catch {

      // Keep the fallback error message.

    }

    throw new Error(message)

  }

  if (response.status === 204) {

    return undefined as T

  }

  return response.json() as Promise<T>

}

export const patientApi = {

  list(search = '', status = ''): Promise<Patient[]> {

    const params = new URLSearchParams()

    if (search.trim()) {

      params.set('search', search.trim())

    }

    if (status) {

      params.set('status', status)

    }

    const query = params.toString()

    return request<Patient[]>(

      `/patients/${query ? `?${query}` : ''}`,

    )

  },

  create(data: PatientInput): Promise<Patient> {

    return request<Patient>('/patients/', {

      method: 'POST',

      body: JSON.stringify(data),

    })

  },

  update(id: string, data: PatientInput): Promise<Patient> {

    return request<Patient>(`/patients/${id}`, {

      method: 'PATCH',

      body: JSON.stringify(data),

    })

  },

  delete(id: string): Promise<void> {

    return request<void>(`/patients/${id}`, {

      method: 'DELETE',

    })

  },

}

export const departmentApi = {

  list(search = ''): Promise<Department[]> {

    const params = new URLSearchParams()

    if (search.trim()) {

      params.set('search', search.trim())

    }

    const query = params.toString()

    return request<Department[]>(

      `/departments/${query ? `?${query}` : ''}`,

    )

  },

  create(data: DepartmentInput): Promise<Department> {

    return request<Department>('/departments/', {

      method: 'POST',

      body: JSON.stringify(data),

    })

  },

  update(

    id: string,

    data: Partial<DepartmentInput>,

  ): Promise<Department> {

    return request<Department>(`/departments/${id}`, {

      method: 'PATCH',

      body: JSON.stringify(data),

    })

  },

  delete(id: string): Promise<void> {

    return request<void>(`/departments/${id}`, {

      method: 'DELETE',

    })

  },

}

export const staffApi = {

  list(

    search = '',

    status = '',

    departmentId = '',

  ): Promise<Staff[]> {

    const params = new URLSearchParams()

    if (search.trim()) {

      params.set('search', search.trim())

    }

    if (status) {

      params.set('status', status)

    }

    if (departmentId) {

      params.set('department_id', departmentId)

    }

    const query = params.toString()

    return request<Staff[]>(

      `/staff/${query ? `?${query}` : ''}`,

    )

  },

  create(data: StaffInput): Promise<Staff> {

    return request<Staff>('/staff/', {

      method: 'POST',

      body: JSON.stringify(data),

    })

  },

  update(

    id: string,

    data: Partial<StaffInput>,

  ): Promise<Staff> {

    return request<Staff>(`/staff/${id}`, {

      method: 'PATCH',

      body: JSON.stringify(data),

    })

  },

  delete(id: string): Promise<void> {

    return request<void>(`/staff/${id}`, {

      method: 'DELETE',

    })

  },

}

export const bedApi = {

  list(

    search = '',

    status = '',

    departmentId = '',

  ): Promise<Bed[]> {

    const params = new URLSearchParams()

    if (search.trim()) {

      params.set('search', search.trim())

    }

    if (status) {

      params.set('status', status)

    }

    if (departmentId) {

      params.set('department_id', departmentId)

    }

    const query = params.toString()

    return request<Bed[]>(

      `/beds/${query ? `?${query}` : ''}`,

    )

  },

  create(data: BedInput): Promise<Bed> {

    return request<Bed>('/beds/', {

      method: 'POST',

      body: JSON.stringify(data),

    })

  },

  update(

    id: string,

    data: Partial<BedInput>,

  ): Promise<Bed> {

    return request<Bed>(`/beds/${id}`, {

      method: 'PATCH',

      body: JSON.stringify(data),

    })

  },

  delete(id: string): Promise<void> {

    return request<void>(`/beds/${id}`, {

      method: 'DELETE',

    })

  },

}

export const appointmentApi = {

  list(

    status = '',

    departmentId = '',

    patientId = '',

  ): Promise<Appointment[]> {

    const params = new URLSearchParams()

    if (status) {

      params.set('status', status)

    }

    if (departmentId) {

      params.set('department_id', departmentId)

    }

    if (patientId) {

      params.set('patient_id', patientId)

    }

    const query = params.toString()

    return request<Appointment[]>(

      `/appointments/${query ? `?${query}` : ''}`,

    )

  },

  create(data: AppointmentInput): Promise<Appointment> {

    return request<Appointment>('/appointments/', {

      method: 'POST',

      body: JSON.stringify(data),

    })

  },

  update(

    id: string,

    data: Partial<AppointmentInput>,

  ): Promise<Appointment> {

    return request<Appointment>(`/appointments/${id}`, {

      method: 'PATCH',

      body: JSON.stringify(data),

    })

  },

  delete(id: string): Promise<void> {

    return request<void>(`/appointments/${id}`, {

      method: 'DELETE',

    })

  },

}

export const admissionApi = {

  list(

    status = '',

    patientId = '',

  ): Promise<Admission[]> {

    const params = new URLSearchParams()

    if (status) {

      params.set('status', status)

    }

    if (patientId) {

      params.set('patient_id', patientId)

    }

    const query = params.toString()

    return request<Admission[]>(

      `/admissions/${query ? `?${query}` : ''}`,

    )

  },

  create(data: AdmissionInput): Promise<Admission> {

    return request<Admission>('/admissions/', {

      method: 'POST',

      body: JSON.stringify(data),

    })

  },

  update(

    id: string,

    data: Partial<AdmissionInput>,

  ): Promise<Admission> {

    return request<Admission>(`/admissions/${id}`, {

      method: 'PATCH',

      body: JSON.stringify(data),

    })

  },

  delete(id: string): Promise<void> {

    return request<void>(`/admissions/${id}`, {

      method: 'DELETE',

    })

  },

}

export const dashboardApi = {

  summary(startAt?: string, endAt?: string): Promise<DashboardSummary> {
    const params = new URLSearchParams()
    if (startAt) params.set('start_at', startAt)
    if (endAt) params.set('end_at', endAt)
    const query = params.toString()
    return request<DashboardSummary>(
      `/dashboard/summary${query ? `?${query}` : ''}`,
    )
  },

}

export const analyticsApi = {

  overview: async (): Promise<AnalyticsOverview> => {

    return request<AnalyticsOverview>('/analytics/overview')

  },

}

export const forecastingApi = {

  demand: async (): Promise<DemandForecastResponse> => {

    return request<DemandForecastResponse>('/forecasting/demand')

  },

}

export const workforceApi = {

  optimize: async (): Promise<WorkforceOptimizationResponse> => {

    return request<WorkforceOptimizationResponse>('/workforce/optimize')

  },

}

export const explainabilityApi = {

  demand: async (): Promise<ExplainabilityResponse> => {

    return request<ExplainabilityResponse>('/explainability/demand')

  },

}

export const digitalTwinApi = {

  simulate: async (): Promise<DigitalTwinResponse> => {

    return request<DigitalTwinResponse>('/digital-twin/simulate')

  },

  scenario: async (

    payload: {

      demand_change_percentage: number

      doctor_change: number

      nurse_change: number

      simulation_duration_hours: number

    },

  ): Promise<ScenarioResponse> => {

    return request<ScenarioResponse>('/digital-twin/scenario', {

      method: 'POST',

      body: JSON.stringify(payload),

    })

  },

}

export const decisionSupportApi = {

  overview: async (): Promise<DecisionSupportResponse> => {

    return request<DecisionSupportResponse>('/decision-support/overview')

  },

}

/**

 * Scenario Comparison

 *

 * Runs multiple Digital Twin scenarios and returns

 * a consolidated comparison.

 */

export const scenarioComparisonApi = {

  compare: async (

    scenarios: ScenarioComparisonRequestItem[],

  ): Promise<ScenarioComparisonResponse> => {

    return request<ScenarioComparisonResponse>(

      '/scenario-comparison/compare',

      {

        method: 'POST',

        body: JSON.stringify({ scenarios }),

      },

    )

  },

}

export const cyberResilienceApi = {

  getOverview: async (

    eventCount = 200,

  ): Promise<CyberResilienceResponse> => {

    return request<CyberResilienceResponse>(

      `/cyber-resilience/overview?event_count=${eventCount}`,

    )

  },

}

export const hospitalApi = {

  list(): Promise<Hospital[]> {

    return request<Hospital[]>('/hospitals/')

  },

}


function createResourceApi(endpoint: string) {
  return {
    list(
      search = '',
      category = '',
      status = '',
    ): Promise<ResourceApiRecord[]> {
      const params = new URLSearchParams()

      if (search.trim()) {
        params.set('search', search.trim())
      }

      if (category) {
        params.set('category', category)
      }

      if (status) {
        params.set('status', status)
      }

      const query = params.toString()

      return request<ResourceApiRecord[]>(
        `/${endpoint}/${query ? `?${query}` : ''}`,
      )
    },

    get(id: string): Promise<ResourceApiRecord> {
      return request<ResourceApiRecord>(
        `/${endpoint}/${id}`,
      )
    },

    create(data: ResourceApiInput): Promise<ResourceApiRecord> {
      return request<ResourceApiRecord>(
        `/${endpoint}/`,
        {
          method: 'POST',
          body: JSON.stringify(data),
        },
      )
    },

    update(
      id: string,
      data: Partial<ResourceApiInput>,
    ): Promise<ResourceApiRecord> {
      return request<ResourceApiRecord>(
        `/${endpoint}/${id}`,
        {
          method: 'PATCH',
          body: JSON.stringify(data),
        },
      )
    },

    delete(id: string): Promise<void> {
      return request<void>(
        `/${endpoint}/${id}`,
        {
          method: 'DELETE',
        },
      )
    },
  }
}

export const medicalEquipmentApi =
  createResourceApi('medical-equipment')

export const suppliesInventoryApi =
  createResourceApi('supplies-inventory')

export const pharmacyStockApi =
  createResourceApi('pharmacy-stock')


export const simulationApi = {
  overview(hospitalId: string): Promise<SimulationOverview> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationOverview>(`/simulation/overview?${params}`)
  },

  configurations(hospitalId: string): Promise<SimulationConfiguration[]> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationConfiguration[]>(
      `/simulation/configurations?${params}`,
    )
  },

  createConfiguration(data: {
    hospital_id: string
    name: string
    speed_multiplier: number
    duration_minutes: number
    settings: Record<string, unknown>
  }): Promise<SimulationConfiguration> {
    return request<SimulationConfiguration>('/simulation/configurations', {
      method: 'POST',
      body: JSON.stringify(data),
    })
  },

  updateConfiguration(
    configurationId: string,
    hospitalId: string,
    data: Partial<
      Pick<
        SimulationConfiguration,
        'name' | 'speed_multiplier' | 'duration_minutes' | 'settings' | 'is_active'
      >
    >,
  ): Promise<SimulationConfiguration> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationConfiguration>(
      `/simulation/configurations/${configurationId}?${params}`,
      { method: 'PATCH', body: JSON.stringify(data) },
    )
  },

  createRun(configurationId: string, hospitalId: string): Promise<SimulationRun> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationRun>(`/simulation/runs?${params}`, {
      method: 'POST',
      body: JSON.stringify({ configuration_id: configurationId }),
    })
  },

  runs(hospitalId: string): Promise<SimulationRun[]> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationRun[]>(`/simulation/runs?${params}`)
  },

  control(
    runId: string,
    hospitalId: string,
    action: 'start' | 'pause' | 'resume' | 'stop',
  ): Promise<SimulationRun> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationRun>(
      `/simulation/runs/${runId}/${action}?${params}`,
      { method: 'POST' },
    )
  },

  updateSpeed(
    runId: string,
    hospitalId: string,
    speedMultiplier: number,
  ): Promise<SimulationRun> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationRun>(
      `/simulation/runs/${runId}/speed?${params}`,
      {
        method: 'PATCH',
        body: JSON.stringify({ speed_multiplier: speedMultiplier }),
      },
    )
  },

  events(
    runId: string,
    hospitalId: string,
    status?: string,
  ): Promise<SimulationEvent[]> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    if (status) params.set('status', status)
    return request<SimulationEvent[]>(
      `/simulation/runs/${runId}/events?${params}`,
    )
  },

  eventActions(
    runId: string,
    eventId: string,
    hospitalId: string,
  ): Promise<SimulationEventAction[]> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationEventAction[]>(
      `/simulation/runs/${runId}/events/${eventId}/actions?${params}`,
    )
  },

  requeueEvent(
    runId: string,
    eventId: string,
    hospitalId: string,
    reason: string,
  ): Promise<SimulationEvent> {
    const params = new URLSearchParams({ hospital_id: hospitalId })
    return request<SimulationEvent>(
      `/simulation/runs/${runId}/events/${eventId}/requeue?${params}`,
      { method: 'POST', body: JSON.stringify({ reason }) },
    )
  },

  workers(): Promise<SimulationWorker[]> {
    return request<SimulationWorker[]>('/simulation/workers')
  },
}

export const networkSurgeApi = {
  createAssessment(
    payload: NetworkAssessmentCreate,
  ): Promise<NetworkSurgeAssessmentResponse> {
    return request<NetworkSurgeAssessmentResponse>(
      '/network-resilience/assessments',
      { method: 'POST', body: JSON.stringify(payload) },
    )
  },

  listAssessments(limit = 20): Promise<NetworkAssessmentListResponse> {
    const params = new URLSearchParams({ limit: String(limit) })
    return request<NetworkAssessmentListResponse>(
      `/network-resilience/assessments?${params}`,
    )
  },

  getAssessment(id: string): Promise<NetworkSurgeAssessmentResponse> {
    return request<NetworkSurgeAssessmentResponse>(
      `/network-resilience/assessments/${encodeURIComponent(id)}`,
    )
  },

  listRecommendations(
    status?: string,
    limit = 50,
  ): Promise<NetworkRecommendationListResponse> {
    const params = new URLSearchParams({ limit: String(limit) })
    if (status) params.set('status', status)
    return request<NetworkRecommendationListResponse>(
      `/network-resilience/recommendations?${params}`,
    )
  },

  getRecommendation(id: string): Promise<RecommendationLifecycleResponse> {
    return request<RecommendationLifecycleResponse>(
      `/network-resilience/recommendations/${encodeURIComponent(id)}`,
    )
  },

  review(
    id: string,
    payload: { reason: string; idempotency_key: string },
  ): Promise<RecommendationLifecycleResponse> {
    return request<RecommendationLifecycleResponse>(
      `/network-resilience/recommendations/${encodeURIComponent(id)}/review`,
      { method: 'POST', body: JSON.stringify(payload) },
    )
  },

  decide(
    id: string,
    payload: {
      action: 'approve' | 'reject' | 'cancel'
      reason: string
      idempotency_key: string
    },
  ): Promise<RecommendationLifecycleResponse> {
    return request<RecommendationLifecycleResponse>(
      `/network-resilience/recommendations/${encodeURIComponent(id)}/decisions`,
      { method: 'POST', body: JSON.stringify(payload) },
    )
  },

  monitor(
    id: string,
    payload: {
      source: 'operational' | 'model' | 'combined' | 'simulation'
      idempotency_key: string
      note?: string
    },
  ): Promise<RecommendationLifecycleResponse> {
    return request<RecommendationLifecycleResponse>(
      `/network-resilience/recommendations/${encodeURIComponent(id)}/monitor`,
      { method: 'POST', body: JSON.stringify(payload) },
    )
  },

  resolve(
    id: string,
    payload: { reason: string; idempotency_key: string },
  ): Promise<RecommendationLifecycleResponse> {
    return request<RecommendationLifecycleResponse>(
      `/network-resilience/recommendations/${encodeURIComponent(id)}/resolve`,
      { method: 'POST', body: JSON.stringify(payload) },
    )
  },
}


export const dataRefreshApi = {
  refresh(): Promise<{ status: string; message: string; patients_added?: number; appointments_added?: number; admissions_added?: number }> {
    return request('/data/refresh', { method: 'POST' })
  },
}
