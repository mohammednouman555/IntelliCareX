
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { digitalTwinApi } from '../services/api'
import type {
  DigitalTwinResponse,
  ScenarioResponse,
} from '../types/digitalTwin'

function numberOrZero(value: number | null | undefined): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

function display(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 1,
  }).format(value)
}

function sourceIsSynthetic(source: string): boolean {
  return source.toLowerCase().includes('synthetic')
}

function validateSimulation(data: DigitalTwinResponse): string | null {
  if (!data || !data.summary || !Array.isArray(data.departments)) {
    return 'The Digital Twin API returned an incomplete simulation response.'
  }

  const numericFields = [
    data.summary.simulation_duration_hours,
    data.summary.total_patients_arrived,
    data.summary.total_patients_completed,
    data.summary.average_wait_minutes,
    data.summary.overall_resource_utilization_percentage,
  ]

  if (numericFields.some((value) => !Number.isFinite(value))) {
    return 'The simulation summary contains invalid numeric values.'
  }

  if (
    data.departments.some((item) =>
      [
        item.patients_arrived,
        item.patients_completed,
        item.average_wait_minutes,
        item.average_queue_length,
        item.resource_utilization_percentage,
      ].some((value) => !Number.isFinite(value)),
    )
  ) {
    return 'At least one department contains invalid simulation values.'
  }

  return null
}

export default function DigitalTwinPage() {
  const [data, setData] = useState<DigitalTwinResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [scenario, setScenario] = useState<ScenarioResponse | null>(null)
  const [scenarioLoading, setScenarioLoading] = useState(false)
  const [scenarioError, setScenarioError] = useState<string | null>(null)

  const [demandChange, setDemandChange] = useState(20)
  const [doctorChange, setDoctorChange] = useState(-2)
  const [nurseChange, setNurseChange] = useState(-3)
  const [simulationHours, setSimulationHours] = useState(24)

  const runSimulation = useCallback(async () => {
    setLoading(true)
    setError(null)

    try {
      const result = await digitalTwinApi.simulate()
      const validationError = validateSimulation(result)

      if (validationError) {
        throw new Error(validationError)
      }

      setData(result)
    } catch (err) {
      console.error('Digital Twin simulation error:', err)
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to run the Digital Twin simulation.',
      )
    } finally {
      setLoading(false)
    }
  }, [])

  const runScenario = useCallback(async () => {
    setScenarioLoading(true)
    setScenarioError(null)

    try {
      const result = await digitalTwinApi.scenario({
        demand_change_percentage: demandChange,
        doctor_change: doctorChange,
        nurse_change: nurseChange,
        simulation_duration_hours: simulationHours,
      })

      if (
        !result ||
        !result.summary ||
        !Array.isArray(result.departments) ||
        !Array.isArray(result.results)
      ) {
        throw new Error('The scenario API returned an incomplete result.')
      }

      setScenario(result)
    } catch (err) {
      console.error('Digital Twin scenario error:', err)
      setScenarioError(
        err instanceof Error
          ? err.message
          : 'Unable to run the scenario simulation.',
      )
    } finally {
      setScenarioLoading(false)
    }
  }, [demandChange, doctorChange, nurseChange, simulationHours])

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void runSimulation()
    }, 0)
    return () => window.clearTimeout(timeoutId)
  }, [runSimulation])

  const departmentData = useMemo(
    () =>
      (data?.departments ?? []).map((item) => ({
        department: item.department,
        arrived: numberOrZero(item.patients_arrived),
        completed: numberOrZero(item.patients_completed),
        waiting: numberOrZero(item.average_wait_minutes),
        queue: numberOrZero(item.average_queue_length),
        utilization: numberOrZero(item.resource_utilization_percentage),
      })),
    [data],
  )

  const scenarioDepartmentData = useMemo(
    () =>
      (scenario?.departments ?? []).map((item) => ({
        department: item.department,
        arrived: numberOrZero(item.patients_arrived),
        completed: numberOrZero(item.patients_completed),
        waiting: numberOrZero(item.average_wait_minutes),
        queue: numberOrZero(item.average_queue_length),
        utilization: numberOrZero(item.resource_utilization_percentage),
      })),
    [scenario],
  )

  const summary = data?.summary
  const synthetic = sourceIsSynthetic(data?.data_source ?? '')

  if (!data && loading) {
    return (
      <div className="page digital-twin-page">
        <div className="workforce-loading">
          <div className="loading-spinner" />
          <h2>Running Digital Twin</h2>
          <p>Loading simulated patient flow and resource results…</p>
        </div>
      </div>
    )
  }

  if (!data && error) {
    return (
      <div className="page digital-twin-page">
        <div className="workforce-error" role="alert">
          <h2>Unable to load Digital Twin</h2>
          <p>{error}</p>
          <button
            type="button"
            className="primary-button"
            onClick={() => void runSimulation()}
            disabled={loading}
          >
            {loading ? 'Retrying…' : 'Run Again'}
          </button>
        </div>
      </div>
    )
  }

  if (!data || !summary) {
    return (
      <div className="page digital-twin-page">
        <h1>Digital Twin</h1>
        <p>No simulation results are available.</p>
      </div>
    )
  }

  const utilization = numberOrZero(
    summary.overall_resource_utilization_percentage,
  )

  return (
    <div className="page digital-twin-page">
      <div className="page-header workforce-header">
        <div>
          <span className="eyebrow">INTELLIGENCE MODULE</span>
          <h1>Digital Twin</h1>
          <p>
            Explore simulated patient flow, waiting time, queues, and resource
            utilization.
          </p>
        </div>
        <button
          type="button"
          className="primary-button"
          onClick={() => void runSimulation()}
          disabled={loading}
        >
          {loading ? 'Running…' : '↻ Run Simulation'}
        </button>
      </div>

      {loading && (
        <p role="status">Refreshing the base simulation…</p>
      )}

      {error && (
        <div className="workforce-error" role="alert">
          <strong>Refresh failed.</strong> {error}
          <p>Showing the last successfully loaded simulation.</p>
        </div>
      )}

      <div className="workforce-source">
        <div className="source-icon">◇</div>
        <div>
          <strong>Simulation Source</strong>
          <span>
            {data.data_source || 'Source not reported'} ·{' '}
            {data.simulation_engine || 'Simulation engine not reported'}
          </span>
        </div>
      </div>

      {data.simulation_assumptions && (
        <div className="workforce-source" role="note">
          <div className="source-icon">i</div>
          <div>
            <strong>Simulation assumptions</strong>
            <span>
              Service time: {data.simulation_assumptions.service_minutes_per_patient ?? 'Not reported'} min per patient.{' '}
              {data.simulation_assumptions.service_time_basis || 'Service time is a model assumption, not measured clinical data.'}{' '}
              {data.simulation_assumptions.resource_basis || ''}
            </span>
          </div>
        </div>
      )}

      {synthetic && (
        <div className="workforce-error" role="note">
          <strong>Synthetic simulation data</strong>
          <p>
            These results describe a simulated environment, not actual
            patients or measured hospital performance. Validate the model and
            its input assumptions before using it for operational planning.
          </p>
        </div>
      )}

      <div className="workforce-kpi-grid">
        <div className="workforce-kpi-card">
          <div className="kpi-icon kpi-blue">◷</div>
          <div className="kpi-content">
            <span>Simulation Duration</span>
            <strong>{display(numberOrZero(summary.simulation_duration_hours))} h</strong>
            <small>Simulated time horizon</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-icon kpi-purple">◎</div>
          <div className="kpi-content">
            <span>Patients Arrived</span>
            <strong>{display(numberOrZero(summary.total_patients_arrived))}</strong>
            <small>Simulated arrivals</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-icon kpi-green">✓</div>
          <div className="kpi-content">
            <span>Patients Completed</span>
            <strong>{display(numberOrZero(summary.total_patients_completed))}</strong>
            <small>Simulated completed events</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-icon kpi-orange">!</div>
          <div className="kpi-content">
            <span>Average Waiting Time</span>
            <strong>{display(numberOrZero(summary.average_wait_minutes))} min</strong>
            <small>As reported by the simulator</small>
          </div>
        </div>
      </div>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">RESOURCE CAPACITY</span>
            <h2>Overall Resource Utilization</h2>
            <p>Reported utilization across the simulated environment.</p>
          </div>
          <strong>{display(utilization)}%</strong>
        </div>

        <div className="utilization-track">
          <div
            className="utilization-fill"
            style={{ width: `${Math.min(Math.max(utilization, 0), 100)}%` }}
          />
        </div>

        {utilization < 0 || utilization > 100 ? (
          <p role="alert">
            Warning: reported utilization is outside the expected 0–100%
            range. Verify the backend calculation.
          </p>
        ) : null}
      </section>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">SIMULATION RESULTS</span>
            <h2>Department Patient Flow</h2>
            <p>Simulated arrivals and completed patients by department.</p>
          </div>
        </div>

        {departmentData.length === 0 ? (
          <p role="status">The simulator returned no department results.</p>
        ) : (
          <div className="digital-twin-chart">
            <ResponsiveContainer width="100%" height={340}>
              <BarChart data={departmentData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="department" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Legend />
                <Bar dataKey="arrived" name="Arrived" fill="#6366f1" />
                <Bar dataKey="completed" name="Completed" fill="#10b981" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      <section className="workforce-card">
        <h2>Department Simulation Details</h2>
        <div className="workforce-table-wrapper">
          <table className="workforce-table">
            <thead>
              <tr>
                <th>Department</th>
                <th>Arrived</th>
                <th>Completed</th>
                <th>Average Wait (min)</th>
                <th>Average Queue</th>
                <th>Utilization</th>
              </tr>
            </thead>
            <tbody>
              {departmentData.length === 0 ? (
                <tr>
                  <td colSpan={6}>No department results were returned.</td>
                </tr>
              ) : (
                departmentData.map((item) => (
                  <tr key={item.department}>
                    <td>{item.department}</td>
                    <td>{display(item.arrived)}</td>
                    <td>{display(item.completed)}</td>
                    <td>{display(item.waiting)}</td>
                    <td>{display(item.queue)}</td>
                    <td>{display(item.utilization)}%</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="workforce-card scenario-simulator">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">WHAT-IF ANALYSIS</span>
            <h2>Scenario Simulator</h2>
            <p>
              Submit alternative demand and staffing assumptions to the
              scenario endpoint.
            </p>
          </div>
        </div>

        <div className="scenario-controls">
          <div className="scenario-control">
            <label htmlFor="twin-demand-change">
              Patient demand change
            </label>
            <div className="scenario-input-row">
              <input
                id="twin-demand-change"
                type="range"
                min="-50"
                max="100"
                step="5"
                value={demandChange}
                onChange={(event) => setDemandChange(Number(event.target.value))}
              />
              <strong>{demandChange > 0 ? '+' : ''}{demandChange}%</strong>
            </div>
          </div>

          <div className="scenario-control">
            <label htmlFor="twin-doctor-change">
              Doctor capacity change
            </label>
            <div className="scenario-input-row">
              <input
                id="twin-doctor-change"
                type="range"
                min="-5"
                max="5"
                step="1"
                value={doctorChange}
                onChange={(event) => setDoctorChange(Number(event.target.value))}
              />
              <strong>{doctorChange > 0 ? '+' : ''}{doctorChange}</strong>
            </div>
          </div>

          <div className="scenario-control">
            <label htmlFor="twin-nurse-change">
              Nurse capacity change
            </label>
            <div className="scenario-input-row">
              <input
                id="twin-nurse-change"
                type="range"
                min="-10"
                max="10"
                step="1"
                value={nurseChange}
                onChange={(event) => setNurseChange(Number(event.target.value))}
              />
              <strong>{nurseChange > 0 ? '+' : ''}{nurseChange}</strong>
            </div>
          </div>

          <div className="scenario-control">
            <label htmlFor="twin-simulation-hours">
              Simulation duration (hours)
            </label>
            <input
              id="twin-simulation-hours"
              type="number"
              min="1"
              max="720"
              value={simulationHours}
              onChange={(event) => setSimulationHours(Number(event.target.value))}
            />
          </div>
        </div>

        <button
          type="button"
          className="primary-button"
          disabled={
            scenarioLoading ||
            !Number.isInteger(simulationHours) ||
            simulationHours < 1 ||
            simulationHours > 720
          }
          onClick={() => void runScenario()}
        >
          {scenarioLoading ? 'Simulating…' : 'Run What-if Scenario'}
        </button>

        {scenarioError && (
          <div className="workforce-error" role="alert">
            {scenarioError}
          </div>
        )}

        {scenario && (
          <div className="scenario-results">
            <div className="workforce-source">
              <div className="source-icon">◇</div>
              <div>
                <strong>Scenario result source</strong>
                <span>
                  {scenario.data_source} · {scenario.simulation_engine}
                </span>
              </div>
            </div>

            {sourceIsSynthetic(scenario.data_source) && (
              <p role="note">
                This scenario uses synthetic data and is for testing, not a
                verified prediction of actual hospital operations.
              </p>
            )}

            <div className="workforce-kpi-grid">
              <div className="workforce-kpi-card">
                <div className="kpi-content">
                  <span>Scenario Arrivals</span>
                  <strong>{display(numberOrZero(scenario.summary.total_patients_arrived))}</strong>
                </div>
              </div>
              <div className="workforce-kpi-card">
                <div className="kpi-content">
                  <span>Scenario Completed</span>
                  <strong>{display(numberOrZero(scenario.summary.total_patients_completed))}</strong>
                </div>
              </div>
              <div className="workforce-kpi-card">
                <div className="kpi-content">
                  <span>Average Wait</span>
                  <strong>{display(numberOrZero(scenario.summary.average_wait_minutes))} min</strong>
                </div>
              </div>
              <div className="workforce-kpi-card">
                <div className="kpi-content">
                  <span>Resource Utilization</span>
                  <strong>{display(numberOrZero(scenario.summary.overall_resource_utilization_percentage))}%</strong>
                </div>
              </div>
            </div>

            {scenarioDepartmentData.length > 0 ? (
              <div className="digital-twin-chart">
                <ResponsiveContainer width="100%" height={320}>
                  <BarChart data={scenarioDepartmentData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="department" />
                    <YAxis allowDecimals={false} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="arrived" name="Arrived" fill="#6366f1" />
                    <Bar dataKey="completed" name="Completed" fill="#10b981" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p>No department-level scenario data was returned.</p>
            )}

            <h3>Scenario Decision Analysis</h3>
            <p>
              Risk level: <strong>{scenario.decision_analysis.risk_level}</strong>
              {' · '}
              Risk score: <strong>{display(numberOrZero(scenario.decision_analysis.risk_score))}</strong>
            </p>
            <p>{scenario.decision_analysis.explanation}</p>

            {scenario.decision_analysis.recommendations.length > 0 ? (
              <ul>
                {scenario.decision_analysis.recommendations.map((item, index) => (
                  <li key={`${item.title}-${index}`}>
                    <strong>{item.priority}: {item.title}</strong>
                    {' — '}{item.description}
                    {item.department ? ` (Department: ${item.department})` : ''}
                  </li>
                ))}
              </ul>
            ) : (
              <p>No scenario recommendations were returned.</p>
            )}

            <h3>Scenario Workforce Plan</h3>
            <p>
              Required: {display(numberOrZero(scenario.workforce_plan.summary.total_required_staff))}
              {' · '}Allocated: {display(numberOrZero(scenario.workforce_plan.summary.total_allocated_staff))}
              {' · '}Shortage: {display(numberOrZero(scenario.workforce_plan.summary.total_shortage))}
            </p>

            <div className="workforce-table-wrapper">
              <table className="workforce-table">
                <thead>
                  <tr>
                    <th>Department</th>
                    <th>Role</th>
                    <th>Required</th>
                    <th>Available Pool</th>
                    <th>Allocated</th>
                    <th>Shortage</th>
                  </tr>
                </thead>
                <tbody>
                  {scenario.workforce_plan.allocations.length === 0 ? (
                    <tr>
                      <td colSpan={6}>No workforce allocation rows were returned.</td>
                    </tr>
                  ) : (
                    scenario.workforce_plan.allocations.map((item, index) => (
                      <tr key={`${item.department}-${item.role}-${index}`}>
                        <td>{item.department}</td>
                        <td>{item.role}</td>
                        <td>{display(numberOrZero(item.required_staff))}</td>
                        <td>{display(numberOrZero(item.available_pool))}</td>
                        <td>{display(numberOrZero(item.allocated_staff))}</td>
                        <td>{display(numberOrZero(item.shortage))}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      <p className="forecast-source">
        Digital Twin results are model outputs, not observed clinical outcomes.
        Validate model assumptions, resource constraints, and repeated-run
        behavior before using simulations to support operational decisions.
      </p>
    </div>
  )
}
