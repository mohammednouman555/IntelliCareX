import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'

import { hospitalApi, simulationApi } from '../../services/api'
import type { User } from '../../types/auth'
import type {
  SimulationConfiguration,
  SimulationEvent,
  SimulationEventAction,
  SimulationOverview,
  SimulationRun,
  SimulationWorker,
} from '../../types/simulation'
import type { Hospital } from '../../types/hospital'
import './SimulationControlCenter.css'

type Props = {
  user: User
}

const initialConfiguration = {
  name: '',
  speed_multiplier: 1,
  duration_minutes: 60,
  settings: JSON.stringify({
    random_seed: null,
    workload: { enabled: true },
  }, null, 2),
}

function displayTime(value: string | null): string {
  return value ? new Date(value).toLocaleString() : 'Not started'
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Simulation request failed.'
}

export default function SimulationControlCenter({ user }: Props) {
  const isAdmin = user.role === 'Admin'
  const canControl = isAdmin || user.role === 'HospitalAdmin'
  const [hospitals, setHospitals] = useState<Hospital[]>([])
  const [hospitalId, setHospitalId] = useState(user.hospital_id ?? '')
  const [overview, setOverview] = useState<SimulationOverview | null>(null)
  const [comparison, setComparison] = useState<SimulationOverview[]>([])
  const [configurations, setConfigurations] = useState<SimulationConfiguration[]>([])
  const [runs, setRuns] = useState<SimulationRun[]>([])
  const [selectedRunId, setSelectedRunId] = useState('')
  const [events, setEvents] = useState<SimulationEvent[]>([])
  const [failedEvents, setFailedEvents] = useState<SimulationEvent[]>([])
  const [eventActions, setEventActions] = useState<
    Record<string, SimulationEventAction[] | undefined>
  >({})
  const [workers, setWorkers] = useState<SimulationWorker[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [eventError, setEventError] = useState('')
  const [notice, setNotice] = useState('')
  const [configurationForm, setConfigurationForm] = useState(initialConfiguration)
  const [speedDrafts, setSpeedDrafts] = useState<Record<string, string>>({})

  useEffect(() => {
    let cancelled = false

    if (!isAdmin) {
      return
    }

    hospitalApi.list()
      .then((result) => {
        if (cancelled) return
        setHospitals(result)
        setHospitalId((current) => current || result[0]?.id || '')
      })
      .catch((cause: unknown) => {
        if (!cancelled) {
          setError(errorMessage(cause))
          setLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [isAdmin, user.hospital_id])

  const refresh = useCallback(async (showLoading = false) => {
    if (!hospitalId) {
      setLoading(false)
      return
    }
    if (showLoading) setLoading(true)
    setError('')

    try {
      const [nextOverview, nextConfigurations, nextRuns, nextComparison, nextWorkers] =
        await Promise.all([
          simulationApi.overview(hospitalId),
          simulationApi.configurations(hospitalId),
          simulationApi.runs(hospitalId),
          isAdmin
            ? Promise.all(
                hospitals.map((hospital) => simulationApi.overview(hospital.id)),
              )
            : Promise.resolve([]),
          isAdmin ? simulationApi.workers() : Promise.resolve([]),
        ])
      setOverview(nextOverview)
      setConfigurations(nextConfigurations)
      setRuns(nextRuns)
      setComparison(nextComparison)
      setWorkers(nextWorkers)
      setSelectedRunId((current) =>
        nextRuns.some((run) => run.id === current)
          ? current
          : nextRuns[0]?.id ?? '',
      )
      setSpeedDrafts((current) => {
        const next = { ...current }
        for (const run of nextRuns) {
          if (next[run.id] === undefined) {
            next[run.id] = String(run.speed_multiplier)
          }
        }
        return next
      })
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setLoading(false)
    }
  }, [hospitalId, hospitals, isAdmin])

  useEffect(() => {
    const initialTimer = window.setTimeout(() => void refresh(true), 0)
    const pollingTimer = hospitalId
      ? window.setInterval(() => void refresh(), 5000)
      : undefined
    return () => {
      window.clearTimeout(initialTimer)
      if (pollingTimer !== undefined) window.clearInterval(pollingTimer)
    }
  }, [hospitalId, refresh])

  useEffect(() => {
    if (!hospitalId || !selectedRunId) return

    let cancelled = false
    const loadEvents = async () => {
      try {
        const [history, failures] = await Promise.all([
          simulationApi.events(selectedRunId, hospitalId),
          simulationApi.events(selectedRunId, hospitalId, 'failed'),
        ])
        if (cancelled) return
        setEvents(history)
        setFailedEvents(failures)
        setEventError('')
      } catch (cause) {
        if (!cancelled) setEventError(errorMessage(cause))
      }
    }

    void loadEvents()
    const timer = window.setInterval(() => void loadEvents(), 5000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [hospitalId, selectedRunId])

  const selectedHospital = useMemo(
    () => hospitals.find((hospital) => hospital.id === hospitalId),
    [hospitalId, hospitals],
  )
  const selectedRun = runs.find((run) => run.id === selectedRunId)

  async function submitConfiguration(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!hospitalId) return
    setSaving(true)
    setError('')
    setNotice('')
    try {
      const settings: unknown = JSON.parse(configurationForm.settings)
      if (!settings || Array.isArray(settings) || typeof settings !== 'object') {
        throw new Error('Settings must be a JSON object.')
      }
      await simulationApi.createConfiguration({
        hospital_id: hospitalId,
        name: configurationForm.name.trim(),
        speed_multiplier: Number(configurationForm.speed_multiplier),
        duration_minutes: Number(configurationForm.duration_minutes),
        settings: settings as Record<string, unknown>,
      })
      setConfigurationForm(initialConfiguration)
      setNotice('Simulation configuration created.')
      await refresh()
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  async function createRun(configuration: SimulationConfiguration) {
    setSaving(true)
    setError('')
    setNotice('')
    try {
      const run = await simulationApi.createRun(configuration.id, hospitalId)
      setSelectedRunId(run.id)
      setNotice(`Run created from "${configuration.name}".`)
      await refresh()
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  async function runAction(
    run: SimulationRun,
    action: 'start' | 'pause' | 'resume' | 'stop',
  ) {
    setSaving(true)
    setError('')
    setNotice('')
    try {
      await simulationApi.control(run.id, hospitalId, action)
      setNotice(`Simulation ${action} request completed.`)
      await refresh()
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  async function updateSpeed(run: SimulationRun) {
    const value = Number(speedDrafts[run.id])
    if (!Number.isFinite(value) || value <= 0 || value > 100) {
      setError('Speed must be greater than 0 and no more than 100.')
      return
    }
    setSaving(true)
    setError('')
    setNotice('')
    try {
      await simulationApi.updateSpeed(run.id, hospitalId, value)
      setNotice('Simulation speed updated.')
      await refresh()
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  async function toggleConfiguration(configuration: SimulationConfiguration) {
    setSaving(true)
    setError('')
    setNotice('')
    try {
      await simulationApi.updateConfiguration(
        configuration.id,
        hospitalId,
        { is_active: !configuration.is_active },
      )
      setNotice(
        `Configuration ${configuration.is_active ? 'deactivated' : 'activated'}.`,
      )
      await refresh()
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  async function requeueFailedEvent(event: SimulationEvent) {
    const reason = window.prompt('Reason for requeueing this failed event:')
    if (!reason?.trim() || !selectedRunId) return
    setSaving(true)
    setError('')
    setNotice('')
    try {
      await simulationApi.requeueEvent(
        selectedRunId,
        event.id,
        hospitalId,
        reason.trim(),
      )
      setNotice('Failed event requeued. Its previous failure remains in the audit history.')
      setFailedEvents((current) => current.filter((item) => item.id !== event.id))
      setEventActions((current) => ({ ...current, [event.id]: undefined }))
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSaving(false)
    }
  }

  async function toggleEventActions(event: SimulationEvent) {
    if (!selectedRunId) return
    if (eventActions[event.id] !== undefined) {
      setEventActions((current) => ({ ...current, [event.id]: undefined }))
      return
    }
    try {
      const actions = await simulationApi.eventActions(
        selectedRunId,
        event.id,
        hospitalId,
      )
      setEventActions((current) => ({ ...current, [event.id]: actions }))
    } catch (cause) {
      setEventError(errorMessage(cause))
    }
  }

  if (!hospitalId && loading) {
    return <div className="simulation-page" role="status">Loading simulation hospitals…</div>
  }

  if (!hospitalId) {
    return (
      <div className="simulation-page">
        <h1>Simulation Control Center</h1>
        <p role="alert">
          {error || 'Your account is not assigned to a hospital with simulation access.'}
        </p>
      </div>
    )
  }

  return (
    <div className="simulation-page">
      <header className="simulation-header">
        <div>
          <span className="simulation-eyebrow">OPERATIONS SANDBOX</span>
          <h1>Simulation Control Center</h1>
          <p>Manage isolated, hospital-scoped simulation runs and activity.</p>
        </div>
        <div className="simulation-toolbar">
          {isAdmin && (
            <label>
              Hospital
              <select
                value={hospitalId}
                onChange={(event) => {
                  setSelectedRunId('')
                  setHospitalId(event.target.value)
                }}
                aria-label="Select simulation hospital"
              >
                {hospitals.map((hospital) => (
                  <option value={hospital.id} key={hospital.id}>
                    {hospital.name} · {hospital.city}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button
            type="button"
            className="primary-button"
            onClick={() => void refresh(true)}
            disabled={loading}
          >
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
      </header>

      {error && <div className="simulation-alert error" role="alert">{error}</div>}
      {notice && <div className="simulation-alert success" role="status">{notice}</div>}

      {isAdmin && comparison.length > 1 && (
        <section className="simulation-section">
          <div className="simulation-section-title">
            <div>
              <span className="simulation-eyebrow">MULTI-HOSPITAL</span>
              <h2>Hospital activity comparison</h2>
            </div>
          </div>
          <div className="simulation-hospital-grid">
            {comparison.map((item) => {
              const hospital = hospitals.find((entry) => entry.id === item.hospital_id)
              return (
                <button
                  type="button"
                  className={`simulation-hospital-card ${item.hospital_id === hospitalId ? 'selected' : ''}`}
                  key={item.hospital_id}
                  onClick={() => setHospitalId(item.hospital_id)}
                >
                  <strong>{hospital?.name ?? 'Hospital'}</strong>
                  <span>{hospital?.city ?? '—'}</span>
                  <span>{item.active_runs} active · {item.paused_runs} paused</span>
                  <span>{item.patient_arrivals + item.emergency_arrivals} arrivals · {item.admissions} admissions</span>
                </button>
              )
            })}
          </div>
        </section>
      )}

      {overview && (
        <>
          <section className="simulation-kpis" aria-label="Simulation summary">
            {[
              ['Configurations', overview.configurations],
              ['Active runs', overview.active_runs],
              ['Paused runs', overview.paused_runs],
              ['Completed runs', overview.completed_runs],
              ['Failed events', overview.failed_events],
              ['Arrivals', overview.patient_arrivals + overview.emergency_arrivals],
              ['Admissions', overview.admissions],
              [
                'Peak bed utilization',
                `${overview.occupied_simulated_beds}/${overview.total_beds} (${overview.total_beds ? Math.round((overview.occupied_simulated_beds / overview.total_beds) * 100) : 0}%)`,
              ],
            ].map(([label, value]) => (
              <article className="simulation-kpi" key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
              </article>
            ))}
          </section>

          <section className="simulation-section">
            <div className="simulation-section-title">
              <div>
                <span className="simulation-eyebrow">CONFIGURATION</span>
                <h2>{selectedHospital?.name ?? 'Selected hospital'}</h2>
              </div>
            </div>
            {canControl && (
              <form className="simulation-form" onSubmit={(event) => void submitConfiguration(event)}>
                <label>
                  Simulation name
                  <input
                    required
                    minLength={2}
                    maxLength={150}
                    value={configurationForm.name}
                    onChange={(event) => setConfigurationForm({ ...configurationForm, name: event.target.value })}
                  />
                </label>
                <label>
                  Speed multiplier
                  <input
                    type="number"
                    min="0.01"
                    max="100"
                    step="0.1"
                    value={configurationForm.speed_multiplier}
                    onChange={(event) => setConfigurationForm({ ...configurationForm, speed_multiplier: Number(event.target.value) })}
                  />
                </label>
                <label>
                  Duration (minutes)
                  <input
                    type="number"
                    min="1"
                    max="10080"
                    value={configurationForm.duration_minutes}
                    onChange={(event) => setConfigurationForm({ ...configurationForm, duration_minutes: Number(event.target.value) })}
                  />
                </label>
                <label className="simulation-settings-field">
                  Settings (JSON object)
                  <textarea
                        rows={5}
                        aria-label="Simulation settings JSON"
                    value={configurationForm.settings}
                    onChange={(event) => setConfigurationForm({ ...configurationForm, settings: event.target.value })}
                  />
                </label>
                <p className="simulation-help">
                  Settings support a reproducible <code>random_seed</code>, an optional timezone-aware historical
                  <code> start_at</code>, and workload rates/probabilities under <code>workload</code>.
                </p>
                <button className="primary-button" type="submit" disabled={saving}>
                  {saving ? 'Saving…' : 'Create configuration'}
                </button>
              </form>
            )}

            {configurations.length === 0 ? (
              <p className="simulation-empty">No simulation configurations are saved for this hospital.</p>
            ) : (
              <div className="simulation-table-wrap">
                <table className="simulation-table">
                  <thead>
                    <tr><th>Name</th><th>Speed</th><th>Duration</th><th>State</th><th>Actions</th></tr>
                  </thead>
                  <tbody>
                    {configurations.map((configuration) => (
                      <tr key={configuration.id}>
                        <td><strong>{configuration.name}</strong></td>
                        <td>{configuration.speed_multiplier}×</td>
                        <td>{configuration.duration_minutes} min</td>
                        <td><span className={`simulation-badge ${configuration.is_active ? 'active' : ''}`}>{configuration.is_active ? 'Active' : 'Inactive'}</span></td>
                        <td className="simulation-actions">
                          {canControl && (
                            <>
                              <button type="button" className="simulation-button" disabled={saving || !configuration.is_active} onClick={() => void createRun(configuration)}>Create run</button>
                              <button type="button" className="simulation-button secondary" disabled={saving} onClick={() => void toggleConfiguration(configuration)}>{configuration.is_active ? 'Deactivate' : 'Activate'}</button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {isAdmin && (
            <section className="simulation-section">
              <div className="simulation-section-title">
                <div>
                  <span className="simulation-eyebrow">WORKER MONITORING</span>
                  <h2>Simulation workers</h2>
                </div>
              </div>
              {workers.length === 0 ? (
                <p className="simulation-empty">No worker heartbeats have been recorded.</p>
              ) : (
                <div className="simulation-table-wrap">
                  <table className="simulation-table">
                    <thead>
                      <tr><th>Worker</th><th>Health</th><th>Activity</th><th>Last heartbeat</th><th>Last successful event</th><th>Last error</th></tr>
                    </thead>
                    <tbody>
                      {workers.map((worker) => (
                        <tr key={worker.worker_id}>
                          <td>{worker.hostname} · {worker.process_id}<small>{worker.worker_id}</small></td>
                          <td><span className={`simulation-badge ${worker.health_status}`}>{worker.health_status}</span></td>
                          <td>{worker.current_event_id ? `Processing ${worker.current_event_id.slice(0, 8)}` : worker.status}</td>
                          <td>{displayTime(worker.last_heartbeat_at)}</td>
                          <td>{displayTime(worker.last_successful_event_at)}</td>
                          <td>{worker.last_error ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          <section className="simulation-section">
            <div className="simulation-section-title">
              <div>
                <span className="simulation-eyebrow">RUN MANAGEMENT</span>
                <h2>Simulation runs</h2>
              </div>
            </div>
            {runs.length === 0 ? (
              <p className="simulation-empty">No runs exist yet. Create a run from an active configuration.</p>
            ) : (
              <div className="simulation-table-wrap">
                <table className="simulation-table">
                  <thead>
                    <tr><th>Run</th><th>Status</th><th>Simulated time</th><th>Activity</th><th>Controls</th></tr>
                  </thead>
                  <tbody>
                    {runs.map((run) => (
                      <tr key={run.id} className={run.id === selectedRunId ? 'selected-run' : ''}>
                        <td>
                          <button type="button" className="simulation-run-link" onClick={() => setSelectedRunId(run.id)}>{run.id.slice(0, 8)}</button>
                          <small>{displayTime(run.started_at)}</small>
                        </td>
                        <td><span className={`simulation-badge ${run.status}`}>{run.status}</span></td>
                        <td>{displayTime(run.simulated_time)}</td>
                        <td>{run.events_generated} processed events</td>
                        <td className="simulation-actions">
                          {canControl && (
                            <>
                              {run.status === 'pending' && <button className="simulation-button" disabled={saving} onClick={() => void runAction(run, 'start')}>Start</button>}
                              {run.status === 'running' && <button className="simulation-button" disabled={saving} onClick={() => void runAction(run, 'pause')}>Pause</button>}
                              {run.status === 'paused' && <button className="simulation-button" disabled={saving} onClick={() => void runAction(run, 'resume')}>Resume</button>}
                              {['pending', 'running', 'paused'].includes(run.status) && <button className="simulation-button danger" disabled={saving} onClick={() => void runAction(run, 'stop')}>Stop</button>}
                              {['running', 'paused'].includes(run.status) && (
                                <span className="simulation-speed-control">
                                  <input
                                    aria-label={`Speed multiplier for run ${run.id.slice(0, 8)}`}
                                    type="number"
                                    min="0.01"
                                    max="100"
                                    step="0.1"
                                    value={speedDrafts[run.id] ?? String(run.speed_multiplier)}
                                    onChange={(event) => setSpeedDrafts({ ...speedDrafts, [run.id]: event.target.value })}
                                  />
                                  <button className="simulation-button secondary" disabled={saving} onClick={() => void updateSpeed(run)}>Set speed</button>
                                </span>
                              )}
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="simulation-section">
            <div className="simulation-section-title">
              <div>
                <span className="simulation-eyebrow">OPERATIONAL MONITORING</span>
                <h2>Activity &amp; event history</h2>
              </div>
              <label>
                Run
                <select value={selectedRunId} onChange={(event) => setSelectedRunId(event.target.value)}>
                  {runs.map((run) => (
                    <option key={run.id} value={run.id}>{run.id.slice(0, 8)} · {run.status}</option>
                  ))}
                </select>
              </label>
            </div>
            <div className="simulation-activity-grid">
              <span>Emergency arrivals <strong>{overview.emergency_arrivals}</strong></span>
              <span>Appointments <strong>{overview.appointments}</strong></span>
              <span>Discharges <strong>{overview.discharges}</strong></span>
              <span>Staff on duty <strong>{overview.active_staff_shifts}</strong></span>
            </div>
            {eventError && <p className="simulation-alert error" role="alert">{eventError}</p>}
            <h3>Failed events ({selectedRunId ? failedEvents.length : 0})</h3>
            {selectedRunId && failedEvents.length > 0 && (
              <div className="simulation-table-wrap">
                <table className="simulation-table">
                  <thead><tr><th>Event</th><th>Attempts</th><th>Scheduled</th><th>Error and actions</th></tr></thead>
                  <tbody>
                    {failedEvents.map((event) => (
                      <tr key={event.id}>
                        <td>{event.event_type}</td><td>{event.attempts}</td>
                        <td>{displayTime(event.scheduled_at)}</td>
                        <td>
                          <span>{event.error_message ?? 'No error details recorded.'}</span>
                          <div className="simulation-actions">
                            <button type="button" className="simulation-button secondary" onClick={() => void toggleEventActions(event)}>
                              {eventActions[event.id] !== undefined ? 'Hide audit' : 'Audit history'}
                            </button>
                            {canControl && ['running', 'paused'].includes(selectedRun?.status ?? '') && (
                              <button type="button" className="simulation-button" disabled={saving} onClick={() => void requeueFailedEvent(event)}>
                                Requeue
                              </button>
                            )}
                          </div>
                          {eventActions[event.id] !== undefined && (
                            eventActions[event.id]?.length ? (
                              <ul className="simulation-audit-list">
                                {eventActions[event.id]?.map((action) => (
                                  <li key={action.id}>
                                    {action.action} · {displayTime(action.created_at)} · {action.reason}
                                    {action.failure_reason ? ` (failure: ${action.failure_reason})` : ''}
                                  </li>
                                ))}
                              </ul>
                            ) : <p className="simulation-help">No audit actions recorded.</p>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <h3>Recent event history</h3>
            {!selectedRunId || events.length === 0 ? (
              <p className="simulation-empty">No event history is available for this run.</p>
            ) : (
              <div className="simulation-table-wrap">
                <table className="simulation-table">
                  <thead><tr><th>Event</th><th>Status</th><th>Attempts</th><th>Scheduled</th><th>Processed</th></tr></thead>
                  <tbody>
                    {events.map((event) => (
                      <tr key={event.id}>
                        <td>{event.event_type}</td><td><span className={`simulation-badge ${event.status}`}>{event.status}</span></td>
                        <td>{event.attempts}</td><td>{displayTime(event.scheduled_at)}</td><td>{displayTime(event.processed_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}
