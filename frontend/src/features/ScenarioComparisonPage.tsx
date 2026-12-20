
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

import { scenarioComparisonApi } from '../services/api'
import type {
  ScenarioComparisonMetric,
  ScenarioComparisonRequestItem,
  ScenarioComparisonResponse,
} from '../types/scenarioComparison'

const scenarios: ScenarioComparisonRequestItem[] = [
  {
    name: 'Baseline',
    demand_change_percentage: 0,
    doctor_change: 0,
    nurse_change: 0,
    simulation_duration_hours: 24,
  },
  {
    name: 'Demand Surge',
    demand_change_percentage: 20,
    doctor_change: 0,
    nurse_change: 0,
    simulation_duration_hours: 24,
  },
  {
    name: 'Staff Reduction',
    demand_change_percentage: 0,
    doctor_change: -2,
    nurse_change: -3,
    simulation_duration_hours: 24,
  },
  {
    name: 'Combined Stress',
    demand_change_percentage: 20,
    doctor_change: -2,
    nurse_change: -3,
    simulation_duration_hours: 24,
  },
]

function num(value: number | null | undefined): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

function fmt(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 1,
  }).format(value)
}

function syntheticSource(source: string): boolean {
  return source.toLowerCase().includes('synthetic')
}

function validate(data: ScenarioComparisonResponse): string | null {
  if (!data || !Array.isArray(data.scenarios)) {
    return 'The comparison API returned an invalid response.'
  }

  const invalid = data.scenarios.some((scenario) =>
    [
      scenario.patients_arrived,
      scenario.patients_completed,
      scenario.average_wait_minutes,
      scenario.resource_utilization_percentage,
      scenario.staffing_shortage,
      scenario.risk_score,
    ].some((value) => !Number.isFinite(value)),
  )

  return invalid
    ? 'One or more scenarios contain invalid numeric values.'
    : null
}

function metricScore(scenario: ScenarioComparisonMetric): number {
  // A transparent descriptive score for ranking only.
  // It is not a clinical score or a backend risk model.
  return (
    num(scenario.average_wait_minutes) +
    num(scenario.staffing_shortage) * 10 +
    Math.max(0, num(scenario.resource_utilization_percentage) - 80) * 2 +
    num(scenario.risk_score)
  )
}

export default function ScenarioComparisonPage() {
  const [data, setData] = useState<ScenarioComparisonResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadComparison = useCallback(async () => {
    setLoading(true)
    setError(null)

    try {
      const result = await scenarioComparisonApi.compare(scenarios)
      const validationError = validate(result)

      if (validationError) {
        throw new Error(validationError)
      }

      setData(result)
    } catch (err) {
      console.error('Scenario comparison error:', err)
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load scenario comparison.',
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void loadComparison()
    }, 0)
    return () => window.clearTimeout(timeoutId)
  }, [loadComparison])

  const chartData = useMemo(
    () =>
      (data?.scenarios ?? []).map((scenario) => ({
        name: scenario.scenario_name,
        waiting: num(scenario.average_wait_minutes),
        utilization: num(scenario.resource_utilization_percentage),
        shortage: num(scenario.staffing_shortage),
        arrived: num(scenario.patients_arrived),
        completed: num(scenario.patients_completed),
        risk: num(scenario.risk_score),
      })),
    [data],
  )

  const rankedScenarios = useMemo(
    () =>
      [...(data?.scenarios ?? [])].sort(
        (a, b) => metricScore(a) - metricScore(b),
      ),
    [data],
  )

  if (!data && loading) {
    return (
      <div className="page">
        <h1>Scenario Comparison</h1>
        <p role="status">Running comparable scenarios…</p>
      </div>
    )
  }

  if (!data && error) {
    return (
      <div className="page">
        <h1>Scenario Comparison</h1>
        <div className="workforce-error" role="alert">
          <p>{error}</p>
          <button
            type="button"
            className="primary-button"
            onClick={() => void loadComparison()}
            disabled={loading}
          >
            Retry
          </button>
        </div>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="page">
        <h1>Scenario Comparison</h1>
        <p>No scenario results are available.</p>
      </div>
    )
  }

  return (
    <div className="page">
      <div className="page-header workforce-header">
        <div>
          <span className="eyebrow">INTELLIGENCE MODULE</span>
          <h1>Scenario Comparison</h1>
          <p>
            Compare scenarios run with the same simulated duration and
            documented changes to demand and workforce capacity.
          </p>
        </div>
        <button
          type="button"
          className="primary-button"
          onClick={() => void loadComparison()}
          disabled={loading}
        >
          {loading ? 'Comparing…' : '↻ Run Comparison'}
        </button>
      </div>

      {loading && data && (
        <p role="status">Refreshing comparison results…</p>
      )}

      {error && (
        <div className="workforce-error" role="alert">
          <strong>Refresh failed.</strong> {error}
          <p>Showing the last successfully loaded comparison.</p>
        </div>
      )}

      <div className="workforce-source">
        <div className="source-icon">⇄</div>
        <div>
          <strong>Comparison Source</strong>
          <span>{data.data_source || 'Source not reported by the API'}</span>
        </div>
      </div>

      {syntheticSource(data.data_source) && (
        <div className="workforce-error" role="note">
          <strong>Synthetic scenario data</strong>
          <p>
            Results are simulated using development data. They do not establish
            actual hospital performance or guarantee future outcomes.
          </p>
        </div>
      )}

      <div className="workforce-kpi-grid">
        <div className="workforce-kpi-card">
          <div className="kpi-content">
            <span>Best Scenario (API)</span>
            <strong>{data.best_scenario || 'Not reported'}</strong>
            <small>Backend-provided label</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-content">
            <span>Worst Scenario (API)</span>
            <strong>{data.worst_scenario || 'Not reported'}</strong>
            <small>Backend-provided label</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-content">
            <span>Scenarios Returned</span>
            <strong>{data.scenarios.length}</strong>
            <small>Results received from the API</small>
          </div>
        </div>
      </div>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">SCENARIO DEFINITIONS</span>
            <h2>Input Assumptions</h2>
            <p>
              All scenarios use a 24-hour horizon. Values are changes submitted
              to the scenario-comparison API, not observed changes.
            </p>
          </div>
        </div>

        <div className="workforce-table-wrapper">
          <table className="workforce-table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Demand Change</th>
                <th>Doctor Change</th>
                <th>Nurse Change</th>
                <th>Duration</th>
              </tr>
            </thead>
            <tbody>
              {scenarios.map((scenario) => (
                <tr key={scenario.name}>
                  <td>{scenario.name}</td>
                  <td>{scenario.demand_change_percentage}%</td>
                  <td>{scenario.doctor_change}</td>
                  <td>{scenario.nurse_change}</td>
                  <td>{scenario.simulation_duration_hours} hours</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">RESULTS</span>
            <h2>Scenario Metrics</h2>
            <p>
              Compare arrivals, completed patients, waiting time, resource
              utilization, staffing shortage, and the reported risk score.
            </p>
          </div>
        </div>

        <div className="workforce-table-wrapper">
          <table className="workforce-table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Arrived</th>
                <th>Completed</th>
                <th>Average Wait</th>
                <th>Utilization</th>
                <th>Staff Shortage</th>
                <th>Risk Level</th>
                <th>Risk Score</th>
              </tr>
            </thead>
            <tbody>
              {data.scenarios.length === 0 ? (
                <tr>
                  <td colSpan={8}>No scenarios were returned by the API.</td>
                </tr>
              ) : (
                data.scenarios.map((scenario) => (
                  <tr key={scenario.scenario_name}>
                    <td>
                      <strong>{scenario.scenario_name}</strong>
                    </td>
                    <td>{fmt(num(scenario.patients_arrived))}</td>
                    <td>{fmt(num(scenario.patients_completed))}</td>
                    <td>{fmt(num(scenario.average_wait_minutes))} min</td>
                    <td>{fmt(num(scenario.resource_utilization_percentage))}%</td>
                    <td>{fmt(num(scenario.staffing_shortage))}</td>
                    <td>{scenario.risk_level}</td>
                    <td>{fmt(num(scenario.risk_score))}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="workforce-card">
        <h2>Waiting Time by Scenario</h2>
        {chartData.length === 0 ? (
          <p>No scenario results are available to chart.</p>
        ) : (
          <div className="digital-twin-chart">
            <ResponsiveContainer width="100%" height={330}>
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" />
                <YAxis />
                <Tooltip />
                <Legend />
                <Bar dataKey="waiting" name="Average Wait (min)" fill="#d97706" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
        {chartData.length > 0 && chartData.every((item) => item.waiting === 0) && (
          <p role="status" className="forecast-source">
            No queue was observed in these simulation runs. The API returned
            an average waiting time of 0 minutes for every scenario; this is a
            simulated result, not a measured real-world waiting time.
          </p>
        )}
      </section>

      <section className="workforce-card">
        <h2>Resource Utilization by Scenario</h2>
        {chartData.length === 0 ? (
          <p>No scenario results are available to chart.</p>
        ) : (
          <div className="digital-twin-chart">
            <ResponsiveContainer width="100%" height={330}>
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" />
                <YAxis domain={[0, 100]} unit="%" />
                <Tooltip formatter={(value) => `${fmt(Number(value))}%`} />
                <Bar dataKey="utilization" name="Utilization (%)" fill="#6366f1" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      <section className="workforce-card">
        <h2>Transparent Comparative Ranking</h2>
        <p>
          The list below is ranked using a simple display-only score:
          average wait + 10 × staffing shortage + 2 × utilization above 80% +
          the reported risk score. This is not the backend's risk model and is
          not a clinical or validated operational score.
        </p>

        {rankedScenarios.length === 0 ? (
          <p>No scenarios are available to rank.</p>
        ) : (
          <ol>
            {rankedScenarios.map((scenario) => (
              <li key={scenario.scenario_name}>
                <strong>{scenario.scenario_name}</strong>
                {' — display-only score '}
                {fmt(metricScore(scenario))}
              </li>
            ))}
          </ol>
        )}
      </section>

      <p className="forecast-source">
        The API-provided best and worst labels are shown separately from the
        display-only ranking. Verify the backend's selection rule before
        treating those labels as validated conclusions.
      </p>
    </div>
  )
}
