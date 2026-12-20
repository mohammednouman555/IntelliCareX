import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { hospitalApi, networkSurgeApi } from '../services/api'
import type { User } from '../types/auth'
import type { Hospital } from '../types/hospital'
import type {
  NetworkAssessmentCreate,
  NetworkAssessmentListItem,
  NetworkSurgeAssessmentResponse,
  RecoveryTriggerSource,
  RecommendationLifecycleResponse,
  SurgeRecommendation,
} from '../types/surgeResilience'

import './NetworkSurgeResiliencePage.css'

type ScenarioDraft = NonNullable<NetworkAssessmentCreate['scenarios']>[number]

const initialScenarios: ScenarioDraft[] = [
  {
    name: 'Continue current operations',
    demand_change_percentage: 0,
    doctor_change: 0,
    nurse_change: 0,
    simulation_duration_hours: 24,
  },
  {
    name: 'Demand surge sensitivity (+10%)',
    demand_change_percentage: 10,
    doctor_change: 0,
    nurse_change: 0,
    simulation_duration_hours: 24,
  },
  {
    name: 'Hypothetical staffing uplift',
    demand_change_percentage: 0,
    doctor_change: 1,
    nurse_change: 2,
    simulation_duration_hours: 24,
  },
]

function createIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`
}

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—'
  }
  return new Intl.NumberFormat(undefined, {
    maximumFractionDigits: 1,
  }).format(value)
}

function formatTimestamp(value: string | null | undefined): string {
  if (!value) return 'Not available'
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString()
}

function severityClass(value: string): string {
  return `surge-severity surge-severity-${value.toLowerCase()}`
}

function getTriggerSource(
  recommendation: SurgeRecommendation,
): RecoveryTriggerSource {
  const explicitSource = recommendation.payload.trigger_source
  if (explicitSource) return explicitSource

  const observedSeverity =
    recommendation.payload.baseline_observed_pressure_severity
  const modelSeverity =
    recommendation.payload.baseline_model_pressure_severity ??
    (typeof recommendation.payload.evidence.model === 'object' &&
    recommendation.payload.evidence.model !== null &&
    'severity' in recommendation.payload.evidence.model &&
    typeof recommendation.payload.evidence.model.severity === 'string'
      ? recommendation.payload.evidence.model.severity
      : 'unknown')
  const observedTriggered = ['medium', 'high'].includes(observedSeverity)
  const modelTriggered = ['medium', 'high'].includes(modelSeverity)
  if (observedTriggered && modelTriggered) return 'combined'
  if (observedTriggered) return 'operational'
  if (modelTriggered) return 'model'
  return 'unknown'
}

function recoverySourceLabel(source: RecoveryTriggerSource): string {
  if (source === 'operational') return 'Observed operational measurements'
  if (source === 'model') return 'Decision Support model evidence'
  if (source === 'combined') {
    return 'Observed operational and model evidence'
  }
  return 'Unavailable'
}

function isManageRole(user: User): boolean {
  return user.role === 'Admin' || user.role === 'HospitalAdmin'
}

export default function NetworkSurgeResiliencePage({
  user,
}: {
  user: User
}) {
  const canManage = isManageRole(user)
  const [hospitals, setHospitals] = useState<Hospital[]>([])
  const [selectedHospitalIds, setSelectedHospitalIds] = useState<string[]>([])
  const [assessments, setAssessments] = useState<NetworkAssessmentListItem[]>([])
  const [assessment, setAssessment] =
    useState<NetworkSurgeAssessmentResponse | null>(null)
  const [lifecycleById, setLifecycleById] = useState<
    Record<string, RecommendationLifecycleResponse>
  >({})
  const [openAuditId, setOpenAuditId] = useState<string | null>(null)
  const [scenarios, setScenarios] =
    useState<ScenarioDraft[]>(initialScenarios)
  const [weights, setWeights] = useState({
    capacity: 0.6,
    department_label_match: 0.25,
    workforce_signal: 0.15,
  })
  const [thresholds, setThresholds] = useState({
    high_occupancy_percent: 90,
    medium_occupancy_percent: 80,
  })
  const [decisionReason, setDecisionReason] = useState('')
  const [monitorSource, setMonitorSource] =
    useState<'operational' | 'model' | 'combined' | 'simulation'>(
      'operational',
    )
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [busyRecommendationId, setBusyRecommendationId] = useState<
    string | null
  >(null)
  const [error, setError] = useState<string | null>(null)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const history = await networkSurgeApi.listAssessments()
      setAssessments(history.items)
      if (user.role === 'Admin') {
        const availableHospitals = await hospitalApi.list()
        setHospitals(availableHospitals)
        setSelectedHospitalIds((current) => {
          if (current.length) {
            return current.filter((id) =>
              availableHospitals.some((hospital) => hospital.id === id),
            )
          }
          return availableHospitals.slice(0, 12).map((hospital) => hospital.id)
        })
      }
      if (history.items.length) {
        const latest = await networkSurgeApi.getAssessment(
          history.items[0].id,
        )
        setAssessment(latest)
        setLifecycleById({})
      } else {
        setAssessment(null)
        setLifecycleById({})
      }
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : 'Unable to load surge-resilience data.',
      )
    } finally {
      setLoading(false)
    }
  }, [user.role])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadData()
    }, 0)
    return () => window.clearTimeout(timer)
  }, [loadData])

  const pressureCounts = useMemo(() => {
    if (!assessment) return { high: 0, medium: 0, unknown: 0 }
    return {
      high: assessment.report.summary.high_pressure_hospitals,
      medium: assessment.report.summary.medium_pressure_hospitals,
      unknown: assessment.report.summary.unknown_pressure_hospitals,
    }
  }, [assessment])

  const toggleHospital = (hospitalId: string) => {
    setSelectedHospitalIds((current) => {
      if (current.includes(hospitalId)) {
        return current.filter((id) => id !== hospitalId)
      }
      if (current.length >= 12) return current
      return [...current, hospitalId]
    })
  }

  const updateScenario = (
    index: number,
    key: keyof ScenarioDraft,
    value: string | number,
  ) => {
    setScenarios((current) =>
      current.map((scenario, scenarioIndex) =>
        scenarioIndex === index
          ? { ...scenario, [key]: value }
          : scenario,
      ),
    )
  }

  const generateAssessment = async () => {
    if (user.role === 'Admin' && selectedHospitalIds.length === 0) {
      setError('Select at least one hospital for the assessment.')
      return
    }
    setGenerating(true)
    setError(null)
    try {
      const payload: NetworkAssessmentCreate = {
        idempotency_key: createIdempotencyKey(),
        scenarios,
        coordination_weights: weights,
        pressure_thresholds: thresholds,
      }
      if (user.role === 'Admin') {
        payload.hospital_ids = selectedHospitalIds
      }
      const result = await networkSurgeApi.createAssessment(payload)
      setAssessment(result)
      setLifecycleById({})
      setOpenAuditId(null)
      const history = await networkSurgeApi.listAssessments()
      setAssessments(history.items)
    } catch (generationError) {
      setError(
        generationError instanceof Error
          ? generationError.message
          : 'Unable to create the network assessment.',
      )
    } finally {
      setGenerating(false)
    }
  }

  const selectAssessment = async (item: NetworkAssessmentListItem) => {
    setLoading(true)
    setError(null)
    try {
      const result = await networkSurgeApi.getAssessment(item.id)
      setAssessment(result)
      setLifecycleById({})
      setOpenAuditId(null)
    } catch (historyError) {
      setError(
        historyError instanceof Error
          ? historyError.message
          : 'Unable to load the selected assessment.',
      )
    } finally {
      setLoading(false)
    }
  }

  const loadLifecycle = async (recommendationId: string) => {
    setOpenAuditId(recommendationId)
    if (lifecycleById[recommendationId]) return
    try {
      const lifecycle =
        await networkSurgeApi.getRecommendation(recommendationId)
      setLifecycleById((current) => ({
        ...current,
        [recommendationId]: lifecycle,
      }))
    } catch (historyError) {
      setError(
        historyError instanceof Error
          ? historyError.message
          : 'Unable to load the recommendation audit history.',
      )
    }
  }

  const updateRecommendation = async (
    recommendation: SurgeRecommendation,
    action: 'review' | 'approve' | 'reject' | 'cancel' | 'monitor' | 'resolve',
  ) => {
    if (!decisionReason.trim()) {
      setError('Enter a reason before recording this action.')
      return
    }
    setBusyRecommendationId(recommendation.id)
    setError(null)
    try {
      const key = createIdempotencyKey()
      let lifecycle: RecommendationLifecycleResponse
      if (action === 'review') {
        lifecycle = await networkSurgeApi.review(recommendation.id, {
          reason: decisionReason.trim(),
          idempotency_key: key,
        })
      } else if (
        action === 'approve' ||
        action === 'reject' ||
        action === 'cancel'
      ) {
        lifecycle = await networkSurgeApi.decide(recommendation.id, {
          action,
          reason: decisionReason.trim(),
          idempotency_key: key,
        })
      } else if (action === 'monitor') {
        const triggerSource = getTriggerSource(recommendation)
        const source =
          monitorSource === 'simulation'
            ? 'simulation'
            : triggerSource === 'unknown'
              ? 'operational'
              : triggerSource
        lifecycle = await networkSurgeApi.monitor(recommendation.id, {
          source,
          idempotency_key: key,
          note: decisionReason.trim(),
        })
      } else {
        lifecycle = await networkSurgeApi.resolve(recommendation.id, {
          reason: decisionReason.trim(),
          idempotency_key: key,
        })
      }
      setLifecycleById((current) => ({
        ...current,
        [recommendation.id]: lifecycle,
      }))
      setAssessment((current) =>
        current
          ? {
              ...current,
              recommendations: current.recommendations.map((item) =>
                item.id === recommendation.id
                  ? lifecycle.recommendation
                  : item,
              ),
            }
          : current,
      )
      setDecisionReason('')
      setOpenAuditId(recommendation.id)
    } catch (actionError) {
      setError(
        actionError instanceof Error
          ? actionError.message
          : 'Unable to record the recommendation action.',
      )
    } finally {
      setBusyRecommendationId(null)
    }
  }

  if (loading && !assessment && assessments.length === 0) {
    return (
      <main className="page network-surge-page">
        <div className="surge-loading" role="status">
          Loading network surge-resilience data…
        </div>
      </main>
    )
  }

  return (
    <main className="page network-surge-page">
      <header className="surge-page-header">
        <div>
          <p className="surge-eyebrow">INTELLIGENCE / RESILIENCE</p>
          <h1>Network Surge Resilience</h1>
          <p>
            Compare live capacity, existing forecasts, Digital Twin scenarios,
            and simulation activity. Recommendations require human review and
            do not execute operational changes.
          </p>
        </div>
        <button
          type="button"
          className="secondary-button"
          onClick={() => void loadData()}
          disabled={loading || generating}
        >
          Refresh
        </button>
      </header>

      {error && (
        <div className="surge-alert" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)}>
            Dismiss
          </button>
        </div>
      )}

      {canManage && (
        <section className="panel surge-assessment-form">
          <div className="surge-section-heading">
            <div>
              <h2>Run a controlled assessment</h2>
              <p>
                The assessment reads operational data and writes only its
                Feature 2 assessment and audit records.
              </p>
            </div>
            <button
              type="button"
              className="primary-button"
              onClick={() => void generateAssessment()}
              disabled={
                generating ||
                loading ||
                (user.role === 'Admin' && selectedHospitalIds.length === 0)
              }
            >
              {generating ? 'Assessing…' : 'Generate assessment'}
            </button>
          </div>

          {user.role === 'Admin' && (
            <fieldset className="surge-hospital-picker">
              <legend>
                Hospitals in scope ({selectedHospitalIds.length}/12)
              </legend>
              <div className="surge-hospital-options">
                {hospitals.map((hospital) => (
                  <label key={hospital.id}>
                    <input
                      type="checkbox"
                      checked={selectedHospitalIds.includes(hospital.id)}
                      onChange={() => toggleHospital(hospital.id)}
                      disabled={
                        !selectedHospitalIds.includes(hospital.id) &&
                        selectedHospitalIds.length >= 12
                      }
                    />
                    <span>
                      {hospital.name}
                      <small>{hospital.city}</small>
                    </span>
                  </label>
                ))}
                {hospitals.length === 0 && (
                  <p>No hospitals are available in the current account scope.</p>
                )}
              </div>
              <small>
                Scope is administrator-selected; the system has no formal
                network-membership registry.
              </small>
            </fieldset>
          )}

          <details className="surge-configuration">
            <summary>Assessment thresholds, ranking weights, and scenarios</summary>
            <div className="surge-config-grid">
              <label>
                High occupancy threshold (%)
                <input
                  type="number"
                  min="1"
                  max="100"
                  value={thresholds.high_occupancy_percent}
                  onChange={(event) =>
                    setThresholds((current) => ({
                      ...current,
                      high_occupancy_percent: Number(event.target.value),
                    }))
                  }
                />
              </label>
              <label>
                Medium occupancy threshold (%)
                <input
                  type="number"
                  min="0"
                  max="99"
                  value={thresholds.medium_occupancy_percent}
                  onChange={(event) =>
                    setThresholds((current) => ({
                      ...current,
                      medium_occupancy_percent: Number(event.target.value),
                    }))
                  }
                />
              </label>
              <label>
                Capacity weight
                <input
                  type="number"
                  min="0"
                  max="1"
                  step="0.05"
                  value={weights.capacity}
                  onChange={(event) =>
                    setWeights((current) => ({
                      ...current,
                      capacity: Number(event.target.value),
                    }))
                  }
                />
              </label>
              <label>
                Department-label weight
                <input
                  type="number"
                  min="0"
                  max="1"
                  step="0.05"
                  value={weights.department_label_match}
                  onChange={(event) =>
                    setWeights((current) => ({
                      ...current,
                      department_label_match: Number(event.target.value),
                    }))
                  }
                />
              </label>
              <label>
                Active-staff weight
                <input
                  type="number"
                  min="0"
                  max="1"
                  step="0.05"
                  value={weights.workforce_signal}
                  onChange={(event) =>
                    setWeights((current) => ({
                      ...current,
                      workforce_signal: Number(event.target.value),
                    }))
                  }
                />
              </label>
            </div>
            <p className="surge-config-note">
              Weights are normalized by the service. They rank potential
              options only; they do not represent clinical suitability.
            </p>
            <div className="surge-scenario-table-wrap">
              <table className="surge-table">
                <thead>
                  <tr>
                    <th>Scenario (hypothetical)</th>
                    <th>Demand change %</th>
                    <th>Doctor delta</th>
                    <th>Nurse delta</th>
                    <th>Hours</th>
                  </tr>
                </thead>
                <tbody>
                  {scenarios.map((scenario, index) => (
                    <tr key={scenario.name}>
                      <td>
                        <input
                          aria-label={`Scenario ${index + 1} name`}
                          value={scenario.name}
                          onChange={(event) =>
                            updateScenario(index, 'name', event.target.value)
                          }
                        />
                      </td>
                      {(
                        [
                          'demand_change_percentage',
                          'doctor_change',
                          'nurse_change',
                          'simulation_duration_hours',
                        ] as const
                      ).map((key) => (
                        <td key={key}>
                          <input
                            aria-label={`${scenario.name} ${key}`}
                            type="number"
                            value={scenario[key]}
                            onChange={(event) =>
                              updateScenario(
                                index,
                                key,
                                Number(event.target.value),
                              )
                            }
                          />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      )}

      <div className="surge-dashboard-layout">
        <section className="surge-main-column">
          {assessment ? (
            <>
              <section className="surge-summary-grid" aria-label="Network summary">
                <article className="panel surge-summary-card">
                  <span>Hospitals assessed</span>
                  <strong>{assessment.report.summary.hospital_count}</strong>
                  <small>As of {formatTimestamp(assessment.data_as_of)}</small>
                </article>
                <article className="panel surge-summary-card">
                  <span>High pressure</span>
                  <strong className="surge-text-high">{pressureCounts.high}</strong>
                  <small>Observed or model threshold</small>
                </article>
                <article className="panel surge-summary-card">
                  <span>Medium pressure</span>
                  <strong className="surge-text-medium">
                    {pressureCounts.medium}
                  </strong>
                  <small>Observed or model threshold</small>
                </article>
                <article className="panel surge-summary-card">
                  <span>Potential receiving beds</span>
                  <strong>
                    {formatNumber(
                      assessment.report.summary.network_capacity
                        .potential_receiving_beds,
                    )}
                  </strong>
                  <small>Not verified receiving capacity</small>
                </article>
              </section>

              <section className="surge-hospital-list">
                <div className="surge-section-heading">
                  <div>
                    <h2>Hospital network snapshot</h2>
                    <p>
                      Live operational metrics, forecast/Digital Twin signals,
                      and simulation-only activity are shown separately.
                    </p>
                  </div>
                </div>
                {assessment.report.hospitals.map((hospital) => (
                  <article
                    className="panel surge-hospital-card"
                    key={hospital.hospital_id}
                  >
                    <div className="surge-hospital-header">
                      <div>
                        <h3>{hospital.name}</h3>
                        <p>
                          {hospital.city} · snapshot{' '}
                          {formatTimestamp(hospital.as_of)}
                        </p>
                      </div>
                      <span
                        className={severityClass(
                          hospital.overall_pressure_severity,
                        )}
                      >
                        {hospital.overall_pressure_severity}
                      </span>
                    </div>
                    <div className="surge-metric-grid">
                      <div>
                        <span>Live bed occupancy</span>
                        <strong>
                          {hospital.current.occupancy_percentage === null
                            ? 'Unavailable'
                            : `${formatNumber(hospital.current.occupancy_percentage)}%`}
                        </strong>
                      </div>
                      <div>
                        <span>Available / total beds</span>
                        <strong>
                          {hospital.current.available_beds} /{' '}
                          {hospital.current.total_beds}
                        </strong>
                      </div>
                      <div>
                        <span>Active admissions</span>
                        <strong>{hospital.current.active_admissions}</strong>
                      </div>
                      <div>
                        <span>Active staff</span>
                        <strong>{hospital.current.active_staff}</strong>
                      </div>
                      <div>
                        <span>Recent registrations (24h)</span>
                        <strong>
                          {hospital.current.recent_patient_registrations_24h}
                        </strong>
                      </div>
                      <div>
                        <span>Forecast registrations</span>
                        <strong>
                          {hospital.forecast.status === 'unavailable'
                            ? 'Unavailable'
                            : formatNumber(
                                hospital.forecast
                                  .forecast_patient_registrations,
                              )}
                        </strong>
                      </div>
                    </div>

                    <div className="surge-signal-row">
                      <span>
                        Observed: {hospital.observed_pressure_severity}
                      </span>
                      <span>Model signal: {hospital.model_pressure_severity}</span>
                      <span>
                        Forecast period:{' '}
                        {hospital.forecast.period_start ?? 'not available'} –{' '}
                        {hospital.forecast.period_end ?? 'not available'}
                      </span>
                    </div>
                    {hospital.forecast.uncertainty && (
                      <p className="surge-caveat">
                        {hospital.forecast.uncertainty}
                      </p>
                    )}
                    {hospital.risk_signals.map((signal) => (
                      <p
                        className="surge-risk-signal"
                        key={`${hospital.hospital_id}-${signal.type}`}
                      >
                        <strong>{signal.type.replaceAll('_', ' ')}:</strong>{' '}
                        {signal.description}
                      </p>
                    ))}

                    <details className="surge-detail-panel">
                      <summary>Departments, simulation, and model details</summary>
                      <div className="surge-subsection">
                        <h4>Patient-registration history and forecast</h4>
                        <p>
                          {hospital.forecast.history_coverage_days} historical
                          daily observations. The recent trend is{' '}
                          {hospital.forecast.historical_trend.direction}
                          {hospital.forecast.historical_trend.change_percent ===
                          null
                            ? ''
                            : ` (${formatNumber(hospital.forecast.historical_trend.change_percent)}% versus the prior 7 days)`}{' '}
                          using seven-day daily averages. This directional
                          comparison is not a calibrated forecast interval.
                        </p>
                        {(hospital.forecast.recent_historical_points.length >
                          0 ||
                          hospital.forecast.daily_forecast_points.length >
                            0) && (
                          <div
                            className="surge-chart"
                            role="img"
                            aria-label={`Patient registrations for ${hospital.name}: recent history and forecast`}
                          >
                            <ResponsiveContainer width="100%" height={220}>
                              <LineChart
                                data={[
                                  ...hospital.forecast.recent_historical_points.map(
                                    (point) => ({
                                      date: point.date,
                                      actual: point.actual,
                                      forecast: null,
                                    }),
                                  ),
                                  ...hospital.forecast.daily_forecast_points.map(
                                    (point) => ({
                                      date: point.date,
                                      actual: null,
                                      forecast: point.forecast,
                                    }),
                                  ),
                                ]}
                              >
                                <CartesianGrid strokeDasharray="3 3" />
                                <XAxis
                                  dataKey="date"
                                  tickFormatter={(value: string) =>
                                    value.slice(5)
                                  }
                                />
                                <YAxis />
                                <Tooltip />
                                <Line
                                  type="monotone"
                                  dataKey="actual"
                                  name="Historical registrations"
                                  stroke="#2563eb"
                                  dot={false}
                                  connectNulls
                                />
                                <Line
                                  type="monotone"
                                  dataKey="forecast"
                                  name="Forecast registrations"
                                  stroke="#d97706"
                                  dot={false}
                                  connectNulls
                                />
                              </LineChart>
                            </ResponsiveContainer>
                          </div>
                        )}
                      </div>
                      <div className="surge-subsection">
                        <h4>Department capacity (live operational records)</h4>
                        <div className="surge-scenario-table-wrap">
                          <table className="surge-table">
                            <thead>
                              <tr>
                                <th>Department</th>
                                <th>Pressure</th>
                                <th>Occupied / beds</th>
                                <th>Available</th>
                                <th>Admissions / capacity</th>
                                <th>Active staff</th>
                                <th>Upcoming appointments</th>
                              </tr>
                            </thead>
                            <tbody>
                              {hospital.departments.map((department) => (
                                <tr key={department.department_id}>
                                  <td>{department.name}</td>
                                  <td>
                                    <span
                                      className={severityClass(
                                        department.pressure_severity,
                                      )}
                                    >
                                      {department.pressure_severity}
                                    </span>
                                  </td>
                                  <td>
                                    {department.occupied_beds} /{' '}
                                    {department.total_beds}
                                  </td>
                                  <td>{department.available_beds}</td>
                                  <td>
                                    {department.active_admissions} /{' '}
                                    {department.configured_capacity}
                                  </td>
                                  <td>{department.active_staff}</td>
                                  <td>
                                    {department.upcoming_scheduled_appointments}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>

                      <div className="surge-separated-data">
                        <div className="surge-subsection">
                          <h4>Simulation-only activity</h4>
                          {hospital.simulation.status === 'unavailable' ? (
                            <p>{hospital.simulation.reason}</p>
                          ) : (
                            <>
                              <p>
                                Run {hospital.simulation.run_id} ·{' '}
                                {hospital.simulation.status} · simulated time{' '}
                                {formatTimestamp(
                                  hospital.simulation.simulated_time,
                                )}{' '}
                                · speed {hospital.simulation.speed_multiplier}×
                              </p>
                              <p>
                                Simulated patients:{' '}
                                {hospital.simulation.patients?.total ?? 0}
                                {' · '}emergency-status records:{' '}
                                {hospital.simulation.patients
                                  ?.emergency_status_records ?? 0}
                                {' · '}active admissions:{' '}
                                {hospital.simulation.admissions?.active ?? 0}
                                {' · '}bed occupancy:{' '}
                                {hospital.simulation.beds?.occupied ?? 0}/
                                {hospital.simulation.beds?.total ?? 0}
                                {' · '}checked-in appointments:{' '}
                                {hospital.simulation.appointments
                                  ?.checked_in ?? 0}
                                {' · '}staff on duty:{' '}
                                {hospital.simulation.staff_on_duty ?? 0}
                              </p>
                            </>
                          )}
                        </div>
                        <div className="surge-subsection">
                          <h4>Explainability and decision support</h4>
                          {hospital.decision_support ? (
                            <>
                              <p>
                                {hospital.decision_support.data_source}. The
                                existing explanation method is{' '}
                                {hospital.decision_support.explainability_method}
                                {' '}({hospital.decision_support.explainability_model}).
                              </p>
                              <ul>
                                {hospital.decision_support.recommendations.map(
                                  (item) => (
                                    <li key={`${item.title}-${item.department}`}>
                                      <strong>{item.title}</strong>
                                      {': '}
                                      {item.description}
                                    </li>
                                  ),
                                )}
                              </ul>
                              <h4>SHAP explanation of forecast drivers</h4>
                              <ul>
                                {hospital.decision_support
                                  .explainability_feature_importance.slice(0, 3)
                                  .map((item) => (
                                    <li key={item.feature}>
                                      {item.feature}: global importance{' '}
                                      {formatNumber(item.value)}
                                    </li>
                                  ))}
                              </ul>
                              {hospital.decision_support
                                .explainability_forecast_explanations[0] && (
                                <p>
                                  For{' '}
                                  {
                                    hospital.decision_support
                                      .explainability_forecast_explanations[0]
                                      .date
                                  }
                                  , top local factors:{' '}
                                  {hospital.decision_support
                                    .explainability_forecast_explanations[0]
                                    .top_factors.slice(0, 3)
                                    .map(
                                      (factor) =>
                                        `${factor.feature} (${factor.impact}, SHAP ${formatNumber(factor.shap_value)})`,
                                    )
                                    .join('; ')}
                                </p>
                              )}
                            </>
                          ) : (
                            <p>
                              Decision Support unavailable: history or
                              department data did not meet its prerequisites.
                            </p>
                          )}
                        </div>
                      </div>

                      <div className="surge-subsection">
                        <h4>Digital Twin scenario comparison</h4>
                        {hospital.scenario_comparison.status ===
                        'unavailable' ? (
                          <p>{hospital.scenario_comparison.reason}</p>
                        ) : hospital.scenario_comparison.scenarios ? (
                          <>
                            <p>
                              Best relative scenario:{' '}
                              {hospital.scenario_comparison.best_scenario} ·
                              worst relative scenario:{' '}
                              {hospital.scenario_comparison.worst_scenario}
                            </p>
                            <div className="surge-scenario-table-wrap">
                              <table className="surge-table">
                                <thead>
                                  <tr>
                                    <th>Scenario</th>
                                    <th>Risk score*</th>
                                    <th>Average wait (min)</th>
                                    <th>Utilization</th>
                                    <th>Staff shortage</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {hospital.scenario_comparison.scenarios.map(
                                    (scenario) => (
                                      <tr key={scenario.scenario_name}>
                                        <td>{scenario.scenario_name}</td>
                                        <td>{formatNumber(scenario.risk_score)}</td>
                                        <td>
                                          {formatNumber(
                                            scenario.average_wait_minutes,
                                          )}
                                        </td>
                                        <td>
                                          {formatNumber(
                                            scenario.resource_utilization_percentage,
                                          )}
                                          %
                                        </td>
                                        <td>{scenario.staffing_shortage}</td>
                                      </tr>
                                    ),
                                  )}
                                </tbody>
                              </table>
                            </div>
                            <small>
                              *Relative Digital Twin score, not a calibrated
                              probability. Inputs are hypothetical and do not
                              reserve staff or beds.
                            </small>
                          </>
                        ) : (
                          <p>No scenario comparison is available.</p>
                        )}
                      </div>
                    </details>
                  </article>
                ))}
              </section>

              <section className="surge-recommendation-section">
                <div className="surge-section-heading">
                  <div>
                    <h2>Human-reviewed response recommendations</h2>
                    <p>
                      Approval records a decision only; no transfer, staffing,
                      or patient record is changed.
                    </p>
                  </div>
                </div>
                {assessment.recommendations.length === 0 ? (
                  <div className="panel surge-empty-state">
                    No medium or high pressure signals were produced for this
                    assessment. Continue monitoring current operations.
                  </div>
                ) : (
                  assessment.recommendations.map((recommendation) => {
                    const targetHospital = assessment.report.hospitals.find(
                      (item) =>
                        item.hospital_id ===
                        recommendation.payload.target_hospital_id,
                    )
                    const lifecycle = lifecycleById[recommendation.id]
                    const triggerSource = getTriggerSource(recommendation)
                    const recoveryEligibility =
                      lifecycle?.recovery_eligibility
                    const minimumIntervalSeconds =
                      recoveryEligibility?.minimum_interval_seconds ??
                      recommendation.payload.recovery_policy
                        ?.minimum_interval_seconds
                    const busy =
                      busyRecommendationId === recommendation.id
                    return (
                      <article
                        className="panel surge-recommendation-card"
                        key={recommendation.id}
                      >
                        <div className="surge-hospital-header">
                          <div>
                            <p className="surge-eyebrow">
                              {recommendation.category.replaceAll('_', ' ')}
                            </p>
                            <h3>{recommendation.title}</h3>
                          </div>
                          <div className="surge-badge-group">
                            <span
                              className={severityClass(recommendation.severity)}
                            >
                              {recommendation.severity}
                            </span>
                            <span className="surge-status-badge">
                              {recommendation.status.replaceAll('_', ' ')}
                            </span>
                          </div>
                        </div>
                        <p>{recommendation.explanation}</p>
                        <p className="surge-caveat">
                          This is a review prompt, not an instruction to
                          transfer patients or resources.
                        </p>
                        <div className="surge-recovery-status" aria-live="polite">
                          <p>
                            <strong>Original trigger:</strong>{' '}
                            {recoverySourceLabel(triggerSource)}
                          </p>
                          <p>
                            <strong>Recovery evidence:</strong>{' '}
                            {recoveryEligibility
                              ? recoverySourceLabel(
                                  recoveryEligibility.trigger_source,
                                )
                              : recoverySourceLabel(triggerSource)}
                          </p>
                          <p>
                            <strong>Recovery status:</strong>{' '}
                            {recoveryEligibility?.status ??
                              'not yet evaluated'}
                            {' · '}
                            {recoveryEligibility
                              ? `${recoveryEligibility.qualifying_observations}/${recoveryEligibility.required_observations} qualifying observations`
                              : 'qualifying observation count unavailable until monitoring history is loaded'}
                          </p>
                          <p>
                            <strong>Resolution requirement:</strong> two
                            qualifying observations separated by at least{' '}
                            {minimumIntervalSeconds
                              ? `${minimumIntervalSeconds} seconds`
                              : 'the configured minimum interval'}
                            , followed by an authorized human confirmation.
                          </p>
                          {recoveryEligibility?.next_eligible_at && (
                            <p>
                              Next observation eligible after{' '}
                              {formatTimestamp(
                                recoveryEligibility.next_eligible_at,
                              )}
                              .
                            </p>
                          )}
                          <p>
                            {recoveryEligibility?.reason ??
                              (triggerSource === 'unknown'
                                ? 'Comparable trigger evidence is unavailable; this recommendation cannot be resolved from monitoring.'
                                : 'Load recovery history or capture a monitoring observation to evaluate resolution eligibility.')}
                          </p>
                        </div>

                        <details className="surge-detail-panel">
                          <summary>Evidence, alternatives, and limits</summary>
                          <ul className="surge-list">
                            {recommendation.payload.expected_benefits.map(
                              (item) => (
                                <li key={item}>{item}</li>
                              ),
                            )}
                          </ul>
                          <h4>Potential support options (unverified)</h4>
                          {recommendation.payload.potential_support_options
                            .length === 0 ? (
                            <p>
                              No other hospitals were included in this
                              assessment scope.
                            </p>
                          ) : (
                            <div className="surge-scenario-table-wrap">
                              <table className="surge-table">
                                <thead>
                                  <tr>
                                    <th>Hospital</th>
                                    <th>Potential beds</th>
                                    <th>Department label match</th>
                                    <th>Ranking score</th>
                                    <th>Clinical status</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {recommendation.payload.potential_support_options.map(
                                    (option) => (
                                      <tr key={option.hospital_id}>
                                        <td>
                                          {option.hospital_name} · {option.city}
                                        </td>
                                        <td>
                                          {option.potential_receiving_beds}
                                        </td>
                                        <td>
                                          {option.matching_department_labels.join(
                                            ', ',
                                          ) || 'No exact label match'}
                                        </td>
                                        <td>{formatNumber(option.score)}</td>
                                        <td>{option.clinical_compatibility}</td>
                                      </tr>
                                    ),
                                  )}
                                </tbody>
                              </table>
                            </div>
                          )}
                          <ul className="surge-list">
                            {recommendation.payload.risks_and_constraints.map(
                              (item) => (
                                <li key={item}>{item}</li>
                              ),
                            )}
                          </ul>
                          {targetHospital?.scenario_comparison.scenarios && (
                            <p>
                              Target-hospital scenario comparison is available
                              in the hospital details above. Its inputs are
                              explicitly hypothetical.
                            </p>
                          )}
                        </details>

                        {canManage && (
                          <div className="surge-action-area">
                            <label>
                              Reason for this action
                              <textarea
                                value={decisionReason}
                                onChange={(event) =>
                                  setDecisionReason(event.target.value)
                                }
                                rows={2}
                                maxLength={2000}
                                placeholder="Document the human review or observation."
                              />
                            </label>
                            <div className="surge-action-buttons">
                              {recommendation.status === 'generated' && (
                                <button
                                  type="button"
                                  className="primary-button"
                                  disabled={busy}
                                  onClick={() =>
                                    void updateRecommendation(
                                      recommendation,
                                      'review',
                                    )
                                  }
                                >
                                  Start review
                                </button>
                              )}
                              {recommendation.status === 'under_review' && (
                                <>
                                  <button
                                    type="button"
                                    className="primary-button"
                                    disabled={busy}
                                    onClick={() =>
                                      void updateRecommendation(
                                        recommendation,
                                        'approve',
                                      )
                                    }
                                  >
                                    Approve for monitoring
                                  </button>
                                  <button
                                    type="button"
                                    className="secondary-button"
                                    disabled={busy}
                                    onClick={() =>
                                      void updateRecommendation(
                                        recommendation,
                                        'reject',
                                      )
                                    }
                                  >
                                    Reject
                                  </button>
                                </>
                              )}
                              {['generated', 'under_review', 'approved', 'monitoring'].includes(
                                recommendation.status,
                              ) && (
                                <button
                                  type="button"
                                  className="secondary-button"
                                  disabled={busy}
                                  onClick={() =>
                                    void updateRecommendation(
                                      recommendation,
                                      'cancel',
                                    )
                                  }
                                >
                                  Cancel recommendation
                                </button>
                              )}
                              {['approved', 'monitoring'].includes(
                                recommendation.status,
                              ) && (
                                <>
                                  {triggerSource !== 'unknown' ? (
                                    <label className="surge-source-picker">
                                      Monitoring source
                                      <select
                                        value={
                                          monitorSource === 'simulation'
                                            ? 'simulation'
                                            : triggerSource
                                        }
                                        onChange={(event) =>
                                          setMonitorSource(
                                            event.target.value as
                                              | 'operational'
                                              | 'model'
                                              | 'combined'
                                              | 'simulation',
                                          )
                                        }
                                      >
                                        <option value={triggerSource}>
                                          {recoverySourceLabel(triggerSource)}
                                        </option>
                                        <option value="simulation">
                                          Simulation-only evidence (not
                                          eligible for resolution)
                                        </option>
                                      </select>
                                    </label>
                                  ) : (
                                    <p>
                                      Comparable monitoring source unavailable;
                                      this recommendation cannot be resolved.
                                    </p>
                                  )}
                                  <button
                                    type="button"
                                    className="secondary-button"
                                    onClick={() =>
                                      void updateRecommendation(
                                        recommendation,
                                        'monitor',
                                      )
                                    }
                                    disabled={
                                      busy || triggerSource === 'unknown'
                                    }
                                  >
                                    Capture monitoring snapshot
                                  </button>
                                </>
                              )}
                              {recommendation.status === 'monitoring' &&
                                lifecycle?.resolution_eligible && (
                                  <button
                                    type="button"
                                    className="primary-button"
                                    disabled={busy}
                                    onClick={() =>
                                      void updateRecommendation(
                                        recommendation,
                                        'resolve',
                                      )
                                    }
                                  >
                                    Resolve after review
                                  </button>
                                )}
                            </div>
                          </div>
                        )}

                        <button
                          type="button"
                          className="surge-audit-toggle"
                          onClick={() =>
                            openAuditId === recommendation.id
                              ? setOpenAuditId(null)
                              : void loadLifecycle(recommendation.id)
                          }
                        >
                          {openAuditId === recommendation.id
                            ? 'Hide decision and recovery history'
                            : 'Show decision and recovery history'}
                        </button>
                        {openAuditId === recommendation.id && lifecycle && (
                          <div className="surge-audit-history">
                            <h4>Decision audit</h4>
                            {lifecycle.decisions.map((decision) => (
                              <div className="surge-audit-item" key={decision.id}>
                                <strong>{decision.action.replaceAll('_', ' ')}</strong>
                                <span>{formatTimestamp(decision.created_at)}</span>
                                <p>{decision.reason}</p>
                              </div>
                            ))}
                            <h4>Recovery observations</h4>
                            {lifecycle.recovery_snapshots.length === 0 ? (
                              <p>No monitoring snapshots recorded.</p>
                            ) : (
                              lifecycle.recovery_snapshots.map((snapshot) => (
                                <div
                                  className="surge-audit-item"
                                  key={snapshot.id}
                                >
                                  <strong>
                                    {snapshot.source} · {snapshot.recovery_state}
                                  </strong>
                                  <span>
                                    {formatTimestamp(snapshot.created_at)}
                                  </span>
                                  <p>{snapshot.comparison.interpretation}</p>
                                  {snapshot.comparison.note && (
                                    <p>{snapshot.comparison.note}</p>
                                  )}
                                </div>
                              ))
                            )}
                          </div>
                        )}
                      </article>
                    )
                  })
                )}
              </section>

              <section className="panel surge-limitations">
                <h2>Interpretation limits</h2>
                <ul>
                  {assessment.report.limitations.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </section>
            </>
          ) : (
            <section className="panel surge-empty-state">
              <h2>No assessment yet</h2>
              <p>
                {canManage
                  ? 'Generate an assessment to review hospital pressure signals, capacity, and human-controlled response options.'
                  : 'A hospital administrator has not created an assessment for your hospital yet.'}
              </p>
            </section>
          )}
        </section>

        <aside className="panel surge-history-panel">
          <h2>Assessment history</h2>
          <p>Previously persisted read-only snapshots and review records.</p>
          {assessments.length === 0 ? (
            <p>No assessments available.</p>
          ) : (
            <ol>
              {assessments.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    className={
                      assessment?.id === item.id ? 'is-selected' : undefined
                    }
                    onClick={() => void selectAssessment(item)}
                  >
                    <strong>{item.hospital_names.join(', ')}</strong>
                    <span>{formatTimestamp(item.created_at)}</span>
                    <small>
                      {item.high_pressure_hospitals} high ·{' '}
                      {item.medium_pressure_hospitals} medium ·{' '}
                      {item.recommendation_count} recommendations
                    </small>
                  </button>
                </li>
              ))}
            </ol>
          )}
        </aside>
      </div>
    </main>
  )
}
