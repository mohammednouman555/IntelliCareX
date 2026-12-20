
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { decisionSupportApi } from '../services/api'
import type { DecisionSupportResponse } from '../types/decisionSupport'

function n(value: number | null | undefined): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

function fmt(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 1,
  }).format(value)
}

function isSynthetic(source: string): boolean {
  return source.toLowerCase().includes('synthetic')
}

function validate(data: DecisionSupportResponse): string | null {
  if (
    !data ||
    !Array.isArray(data.summary) ||
    !Array.isArray(data.recommendations) ||
    !Array.isArray(data.departments)
  ) {
    return 'The Decision Support API returned an incomplete response.'
  }

  const badDepartment = data.departments.some((item) =>
    [
      item.forecast_demand,
      item.staffing_shortage,
      item.average_wait_minutes,
      item.resource_utilization_percentage,
    ].some((value) => !Number.isFinite(value)),
  )

  if (badDepartment) {
    return 'The department decision data contains invalid numeric values.'
  }

  return null
}

export default function DecisionSupportPage() {
  const [data, setData] = useState<DecisionSupportResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadDecisionSupport = useCallback(async () => {
    setLoading(true)
    setError(null)

    try {
      const result = await decisionSupportApi.overview()
      const validationError = validate(result)

      if (validationError) {
        throw new Error(validationError)
      }

      setData(result)
    } catch (err) {
      console.error('Decision Support loading error:', err)
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load Decision Support.',
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void loadDecisionSupport()
    }, 0)
    return () => window.clearTimeout(timeoutId)
  }, [loadDecisionSupport])

  const chartData = useMemo(
    () =>
      (data?.departments ?? []).map((item) => ({
        department: item.department,
        demand: n(item.forecast_demand),
        shortage: n(item.staffing_shortage),
        wait: n(item.average_wait_minutes),
        utilization: n(item.resource_utilization_percentage),
      })),
    [data],
  )

  if (!data && loading) {
    return (
      <div className="page decision-support-page">
        <div className="workforce-loading">
          <div className="loading-spinner" />
          <h2>Preparing Decision Support</h2>
          <p>Loading integrated hospital intelligence…</p>
        </div>
      </div>
    )
  }

  if (!data && error) {
    return (
      <div className="page decision-support-page">
        <div className="workforce-error" role="alert">
          <h2>Unable to load Decision Support</h2>
          <p>{error}</p>
          <button
            type="button"
            className="primary-button"
            onClick={() => void loadDecisionSupport()}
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
      <div className="page decision-support-page">
        <h1>Decision Support</h1>
        <p>No decision-support response is available.</p>
      </div>
    )
  }

  const synthetic = isSynthetic(data.data_source)

  // Reconcile displayed hospital-level totals with the department breakdown.
  // These checks are presentation-only and do not alter backend calculations.
  const metricValue = (name: string) =>
    n(data.summary.find((metric) => metric.name.toLowerCase() === name.toLowerCase())?.value)
  const departmentForecastTotal = data.departments.reduce(
    (total, item) => total + n(item.forecast_demand),
    0,
  )
  const departmentShortageTotal = data.departments.reduce(
    (total, item) => total + n(item.staffing_shortage),
    0,
  )
  const forecastTotal = metricValue('Forecast Patients')
  const staffingShortageTotal = metricValue('Staffing Shortage')
  const unassignedForecast = n(data.unassigned_forecast_patients)
  const reconciledForecastTotal = departmentForecastTotal + unassignedForecast
  const forecastDifference = forecastTotal - reconciledForecastTotal
  const forecastTolerance = 0.005 * (data.departments.length + 2) + 0.001
  const shortageDifference = staffingShortageTotal - departmentShortageTotal
  const forecastHorizonDays = n(data.forecast_horizon_days)
  const forecastPeriodLabel =
    data.forecast_period_start && data.forecast_period_end
      ? `${data.forecast_period_start} to ${data.forecast_period_end}`
      : forecastHorizonDays > 0
        ? `Next ${forecastHorizonDays} days`
        : 'Period not supplied by API'
  const forecastHorizonLabel =
    forecastHorizonDays > 0
      ? `Next ${forecastHorizonDays} days`
      : 'Forecast period unavailable'

  const criticalDepartments = data.departments.filter(
    (item) => item.risk_level.toLowerCase() === 'critical',
  )

  const highRiskDepartments = data.departments.filter(
    (item) => item.risk_level.toLowerCase() === 'high',
  )

  return (
    <div className="page decision-support-page">
      <div className="page-header workforce-header">
        <div>
          <span className="eyebrow">INTELLIGENCE MODULE</span>
          <h1>Decision Support</h1>
          <p>
            Review the operational indicators and recommendations returned by
            the integrated decision-support service.
          </p>
        </div>

        <button
          type="button"
          className="primary-button"
          onClick={() => void loadDecisionSupport()}
          disabled={loading}
        >
          {loading ? 'Refreshing…' : '↻ Refresh Analysis'}
        </button>
      </div>

      {loading && data && (
        <p role="status">Refreshing decision-support results…</p>
      )}

      {error && (
        <div className="workforce-error" role="alert">
          <strong>Refresh failed.</strong> {error}
          <p>Showing the last successfully loaded results.</p>
        </div>
      )}

      <div className="decision-status-card">
        <div className="decision-status-icon">i</div>
        <div className="decision-status-content">
          <span>OVERALL STATUS REPORTED BY API</span>
          <strong>{data.overall_status || 'Not reported'}</strong>
          <p>
            This status is supplied by the backend. It should be interpreted
            alongside the data source, department metrics, and recommendations.
          </p>
        </div>
      </div>

      <div className="workforce-source">
        <div className="source-icon">◈</div>
        <div>
          <strong>Integrated Intelligence Source</strong>
          <span>{data.data_source || 'Source not reported by the API'}</span>
        </div>
      </div>

      {synthetic && (
        <div className="workforce-error" role="note">
          <strong>Synthetic development data</strong>
          <p>
            Recommendations generated from synthetic inputs are for workflow
            testing. They must not be treated as validated hospital
            recommendations.
          </p>
        </div>
      )}

      <div className="workforce-kpi-grid">
        {data.summary.length === 0 ? (
          <div className="workforce-card">
            No summary metrics were returned by the Decision Support API.
          </div>
        ) : (
          data.summary.map((metric) => (
            <div className="workforce-kpi-card" key={`${metric.name}-${metric.unit}`}>
              <div className="kpi-content">
                <span>{metric.name}</span>
                <strong>
                  {fmt(n(metric.value))}
                  {metric.unit ? (
                    <small className="inline-unit"> {metric.unit}</small>
                  ) : null}
                </strong>
                <small>{metric.status || 'Status not reported'}</small>
              </div>
            </div>
          ))
        )}
      </div>

      {data.summary.some((metric) => metric.name.toLowerCase() === 'average waiting' && metric.value === 0) && (
        <div className="workforce-source" role="note">
          <div className="source-icon">i</div>
          <div>
            <strong>Waiting-time interpretation</strong>
            <span>
              The Digital Twin reported no queue during its simulated period.
              This is a model estimate based on the configured arrival and
              service assumptions, not an observed hospital waiting-time metric.
            </span>
          </div>
        </div>
      )}

      <div className="workforce-source" role="note">
        <div className="source-icon">i</div>
        <div>
          <strong>Forecast period and metric reconciliation</strong>
          <span>
            Forecast horizon: {forecastHorizonLabel} ({forecastPeriodLabel}).
            Department-attributed forecast: {fmt(departmentForecastTotal)} patients;
            unassigned / other: {fmt(unassignedForecast)} patients;
            hospital-level forecast: {fmt(forecastTotal)} patients.
            {Math.abs(forecastDifference) <= forecastTolerance
              ? ' Department-attributed plus unassigned demand reconciles to the hospital total.'
              : ` Unreconciled difference: ${fmt(forecastDifference)} patients. Review department mappings and historical attribution.`}
            {data.forecast_allocation_method
              ? ` Allocation: ${data.forecast_allocation_method}`
              : ''}
            {' '}Department staffing shortage: {fmt(departmentShortageTotal)};
            hospital-level staffing shortage: {fmt(staffingShortageTotal)}.
            {shortageDifference === 0
              ? ' These totals reconcile.'
              : ` Difference: ${fmt(shortageDifference)} staff. The service-level total is retained without changing workforce calculations.`}
          </span>
        </div>
      </div>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">AI DECISION SUPPORT</span>
            <h2>Recommended Actions</h2>
            <p>
              Recommendations returned by the backend. The page does not
              independently validate their clinical or operational suitability.
            </p>
          </div>
        </div>

        {data.recommendations.length === 0 ? (
          <p role="status">
            No recommendations were returned. This does not automatically mean
            that no operational risks exist.
          </p>
        ) : (
          <div className="recommendation-list">
            {data.recommendations.map((item, index) => (
              <div
                className="recommendation-item"
                key={`${item.title}-${index}`}
              >
                <div
                  className={`recommendation-priority ${item.priority.toLowerCase()}`}
                >
                  {item.priority || 'Unspecified'}
                </div>
                <div className="recommendation-content">
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                  {item.department && (
                    <span className="recommendation-department">
                      Department: {item.department}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">DEPARTMENT RISK</span>
            <h2>Operational Risk Overview</h2>
            <p>
              Demand, staffing shortage, average waiting time, resource
              utilization, and risk level as returned by the backend.
            </p>
          </div>
        </div>

        <div className="workforce-table-wrapper">
          <table className="workforce-table">
            <thead>
              <tr>
                <th>Department</th>
                <th>Forecast Demand ({forecastHorizonDays > 0 ? `${forecastHorizonDays}d` : 'period n/a'})</th>
                <th>Staff Shortage</th>
                <th>Average Wait</th>
                <th>Utilization</th>
                <th>Risk Level</th>
              </tr>
            </thead>
            <tbody>
              {data.departments.length === 0 ? (
                <tr>
                  <td colSpan={6}>No department decision data was returned.</td>
                </tr>
              ) : (
                data.departments.map((item) => (
                  <tr key={item.department}>
                    <td><strong>{item.department}</strong></td>
                    <td>{fmt(n(item.forecast_demand))}</td>
                    <td>{fmt(n(item.staffing_shortage))}</td>
                    <td>{fmt(n(item.average_wait_minutes))} min</td>
                    <td>{fmt(n(item.resource_utilization_percentage))}%</td>
                    <td>
                      <span className={`risk-badge ${item.risk_level.toLowerCase()}`}>
                        {item.risk_level}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <div className="decision-chart-grid">
        <section className="workforce-card">
          <h2>Forecast Demand by Department</h2>
          <p className="workforce-muted">
            {forecastHorizonLabel} · {forecastPeriodLabel}
          </p>
          {chartData.length === 0 ? (
            <p>No department metrics are available to chart.</p>
          ) : (
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={chartData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" />
                <YAxis type="category" dataKey="department" width={115} />
                <Tooltip />
                <Bar dataKey="demand" name="Forecast demand" fill="#6366f1" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </section>

        <section className="workforce-card">
          <h2>Staffing Shortage by Department</h2>
          {chartData.length === 0 ? (
            <p>No department metrics are available to chart.</p>
          ) : (
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={chartData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" />
                <YAxis type="category" dataKey="department" width={115} />
                <Tooltip />
                <Bar dataKey="shortage" name="Staff shortage" fill="#d97706" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </section>
      </div>

      <section className="workforce-card">
        <h2>Risk Summary</h2>
        <div className="workforce-kpi-grid">
          <div className="workforce-kpi-card">
            <div className="kpi-content">
              <span>Critical-Risk Departments</span>
              <strong>{criticalDepartments.length}</strong>
              <small>Count of departments labeled Critical</small>
            </div>
          </div>
          <div className="workforce-kpi-card">
            <div className="kpi-content">
              <span>High-Risk Departments</span>
              <strong>{highRiskDepartments.length}</strong>
              <small>Count of departments labeled High</small>
            </div>
          </div>
        </div>
        <p className="forecast-source">
          These counts are derived from the risk labels in the current API
          response. They are not an independent risk calculation.
        </p>
      </section>

      <p className="forecast-source">
        Explainability model: {data.explainability_model || 'Not reported'}.
        {' '}Method: {data.explainability_method || 'Not reported'}.
        {' '}Verify that recommendations have traceable inputs and that failed
        upstream modules are not silently treated as successful results.
      </p>
    </div>
  )
}
