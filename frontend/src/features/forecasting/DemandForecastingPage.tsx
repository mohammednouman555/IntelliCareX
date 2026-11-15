
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { forecastingApi } from '../../services/api'
import type {
  DemandForecastResponse,
  ForecastPoint,
} from '../../types/forecasting'

function safeNumber(value: number | null | undefined): number {
  return typeof value === 'number' && Number.isFinite(value)
    ? Math.max(value, 0)
    : 0
}

function formatValue(value: number | null | undefined): string {
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 1,
  }).format(safeNumber(value))
}

function formatMetricValue(
  value: number | null,
  status: 'available' | 'insufficient_history',
): string {
  if (status === 'insufficient_history' || value === null) {
    return 'Insufficient data'
  }

  return formatValue(value)
}

function formatDate(value: string): string {
  const date = new Date(`${value.slice(0, 10)}T00:00:00`)

  if (Number.isNaN(date.getTime())) {
    return value
  }

  return date.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
  })
}

function isSyntheticSource(source: string): boolean {
  return source.toLowerCase().includes('synthetic')
}

function EmptyChart({ message }: { message: string }) {
  return (
    <div className="chart-container" role="status">
      <p>{message}</p>
    </div>
  )
}

export default function DemandForecastingPage() {
  const [data, setData] = useState<DemandForecastResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const fetchForecast = useCallback(async (): Promise<DemandForecastResponse> => {
    const result = await forecastingApi.demand()

    const validMetricStatuses = ['available', 'insufficient_history']

    if (
      !result ||
      !Array.isArray(result.historical_data) ||
      !Array.isArray(result.forecast_data) ||
      !Array.isArray(result.department_forecasts) ||
      !result.metric_status ||
      !['patients', 'appointments', 'admissions'].every((metric) => {
        const metricStatus =
          result.metric_status[metric as keyof typeof result.metric_status]

        return (
          metricStatus &&
          validMetricStatuses.includes(metricStatus.status) &&
          (metricStatus.message === null ||
            typeof metricStatus.message === 'string')
        )
      })
    ) {
      throw new Error('The forecasting API returned an invalid response.')
    }

    return result
  }, [])

useEffect(() => {
  let cancelled = false

  const loadInitialForecast = async () => {
    try {
      const result = await fetchForecast()

      if (!cancelled) {
        setData(result)
      }
    } catch (err) {
      if (!cancelled) {
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to load demand forecasting data.',
        )
      }
    } finally {
      if (!cancelled) {
        setLoading(false)
      }
    }
  }

  void loadInitialForecast()

  return () => {
      cancelled = true
    }
  }, [fetchForecast])

  const refreshForecast = useCallback(async () => {
    setLoading(true)
    setError(null)

    try {
      const result = await fetchForecast()
      setData(result)
    } catch (err) {
      console.error('Demand forecast loading error:', err)

      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load demand forecasting data.',
      )
    } finally {
      setLoading(false)
    }
  }, [fetchForecast])

  const chartData = useMemo(() => {
    if (!data) {
      return []
    }

    const historyRows = data.historical_data.map((item: ForecastPoint) => ({
      date: formatDate(item.date),
      actual: item.actual,
      forecast: null as number | null,
      sortDate: item.date,
    }))

    const forecastRows = data.forecast_data.map((item: ForecastPoint) => ({
      date: formatDate(item.date),
      actual: null as number | null,
      forecast: item.forecast,
      sortDate: item.date,
    }))

    return [...historyRows, ...forecastRows].sort((a, b) =>
      a.sortDate.localeCompare(b.sortDate),
    )
  }, [data])

  if (!data && loading) {
    return (
      <div className="page">
        <h1>Demand Forecasting</h1>
        <p role="status">Loading demand forecast from the API…</p>
      </div>
    )
  }

  if (!data && error) {
    return (
      <div className="page">
        <div className="page-header">
          <div>
            <h1>Demand Forecasting</h1>
            <p>The forecast could not be loaded.</p>
          </div>
          <button
            type="button"
            className="primary-button"
            onClick={refreshForecast}
            disabled={loading}
          >
            {loading ? 'Retrying…' : 'Retry'}
          </button>
        </div>
        <p role="alert">{error}</p>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="page">
        <h1>Demand Forecasting</h1>
        <p>No forecast response is available.</p>
      </div>
    )
  }

  const synthetic = isSyntheticSource(data.data_source)
  const forecastHorizon = Math.max(
    Math.floor(safeNumber(data.forecast_horizon_days)),
    0,
  )

  const validForecastPoints = data.forecast_data.filter(
    (item) =>
      typeof item.forecast === 'number' &&
      Number.isFinite(item.forecast),
  )

  const validHistoricalPoints = data.historical_data.filter(
    (item) =>
      typeof item.actual === 'number' &&
      Number.isFinite(item.actual),
  )

  const departmentForecasts = data.department_forecasts.filter(
    (item) =>
      typeof item.forecast === 'number' &&
      Number.isFinite(item.forecast),
  )

  const hasForecast = validForecastPoints.length > 0
  const hasHistory = validHistoricalPoints.length > 0
  const hasDepartmentForecasts = departmentForecasts.length > 0

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <span className="eyebrow">INTELLIGENCE MODULE</span>
          <h1>Demand Forecasting</h1>
          <p>
            Historical demand and model-generated estimates for future
            planning.
          </p>
        </div>

        <button
          type="button"
          className="primary-button"
          onClick={refreshForecast}
          disabled={loading}
        >
          {loading ? 'Refreshing…' : '↻ Refresh Forecast'}
        </button>
      </div>

      {error && (
        <div role="alert" className="workforce-error">
          <strong>Refresh failed.</strong> {error}
          <p>
            The page is showing the last successfully loaded forecast.
          </p>
        </div>
      )}

      {loading && data && (
        <p role="status">Refreshing forecast data…</p>
      )}

      <div className="forecast-source">
        <strong>Reported data source:</strong> {data.data_source}
      </div>

      {synthetic && (
        <div className="workforce-error" role="note">
          <strong>Development data warning</strong>
          <p>
            This forecast uses synthetic historical healthcare data. The
            model output is useful for testing the forecasting workflow, but
            it is not a validated prediction of actual hospital demand.
            Department estimates use historical registration rates and are
            baseline estimates, not machine-learning predictions.
          </p>
        </div>
      )}

      <div className="stats-grid">
        <div className="stat-card">
          <span>Forecast Patients</span>
          <strong>
            {formatMetricValue(
              data.total_forecast_patients,
              data.metric_status.patients.status,
            )}
          </strong>
          <small>
            Sum of daily patient forecasts over the next {forecastHorizon}{' '}
            days
          </small>
        </div>

        <div className="stat-card">
          <span>Forecast Appointments</span>
          <strong>
            {formatMetricValue(
              data.total_forecast_appointments,
              data.metric_status.appointments.status,
            )}
          </strong>
          <small>
            Sum of daily appointment forecasts over the next {forecastHorizon}{' '}
            days
          </small>
        </div>

        <div className="stat-card">
          <span>Forecast Admissions</span>
          <strong>
            {formatMetricValue(
              data.total_forecast_admissions,
              data.metric_status.admissions.status,
            )}
          </strong>
          <small>
            Sum of daily admission forecasts over the next {forecastHorizon}{' '}
            days
          </small>
        </div>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Historical and Forecast Patient Demand</h2>
            <p>
              Historical observations and future estimates are displayed as
              separate series. Forecasts are not actual patient counts.
            </p>
          </div>
        </div>

        {hasHistory || hasForecast ? (
          <div className="chart-container">
            <ResponsiveContainer width="100%" height={360}>
              <LineChart
                data={chartData}
                margin={{ top: 12, right: 18, left: 4, bottom: 8 }}
              >
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis
                  dataKey="date"
                  minTickGap={24}
                  tick={{ fontSize: 12 }}
                />
                <YAxis
                  allowDecimals={false}
                  domain={[0, 'auto']}
                />
                <Tooltip
                  labelFormatter={(label) => `Date: ${label}`}
                  formatter={(value, name) => [
                    value === null || value === undefined
                      ? 'No value'
                      : formatValue(Number(value)),
                    name === 'actual'
                      ? 'Historical actual'
                      : 'Forecast estimate',
                  ]}
                />
                <Line
                  type="monotone"
                  dataKey="actual"
                  stroke="#2563eb"
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                  name="Historical actual"
                />
                <Line
                  type="monotone"
                  dataKey="forecast"
                  stroke="#7c3aed"
                  strokeWidth={3}
                  strokeDasharray="6 4"
                  dot
                  connectNulls={false}
                  name="Forecast estimate"
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyChart message="No historical or forecast points were returned by the API." />
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Department Demand Forecast</h2>
            <p>
              Department-level estimates returned by the forecasting service.
            </p>
          </div>
        </div>

        {hasDepartmentForecasts ? (
          <>
            <div className="chart-container">
              <ResponsiveContainer width="100%" height={340}>
                <BarChart
                  data={departmentForecasts}
                  margin={{ top: 12, right: 18, left: 4, bottom: 8 }}
                >
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    dataKey="department"
                    interval={0}
                    angle={-12}
                    textAnchor="end"
                    height={65}
                    tick={{ fontSize: 11 }}
                  />
                  <YAxis allowDecimals={false} domain={[0, 'auto']} />
                  <Tooltip
                    formatter={(value) => [
                      formatValue(Number(value)),
                      'Forecast estimate',
                    ]}
                  />
                  <Bar
                    dataKey="forecast"
                    name="Forecast estimate"
                    fill="#4f46e5"
                    radius={[5, 5, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="workforce-table-wrapper">
              <table className="workforce-table">
                <thead>
                  <tr>
                    <th>Department</th>
                    <th>Forecast Estimate</th>
                    <th>Data Status</th>
                  </tr>
                </thead>
                <tbody>
                  {departmentForecasts.map((item, index) => (
                    <tr key={`${item.department}-${index}`}>
                      <td>{item.department}</td>
                      <td>{formatValue(item.forecast)}</td>
                      <td>Historical-rate baseline</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <EmptyChart message="No department forecast estimates were returned." />
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Forecast Interpretation</h2>
            <p>Important context for using these results responsibly.</p>
          </div>
        </div>

        <ul>
          <li>
            Forecast totals are sums of the daily estimates for the reported
            forecast horizon; they are not observed totals.
          </li>
          <li>
            Historical values and forecasts come from separate API fields and
            should not be treated as interchangeable.
          </li>
          <li>
            {synthetic
              ? 'Synthetic development data must be replaced and the model validated against real historical records before operational use.'
              : 'Confirm the source and model-validation status before using estimates for operational decisions.'}
          </li>
          <li>
            Do not use these predictions alone to make clinical decisions or
            determine patient care.
          </li>
        </ul>
      </section>
    </div>
  )
}
