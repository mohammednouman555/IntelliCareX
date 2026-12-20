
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

import { cyberResilienceApi } from '../services/api'
import type {
  CyberResilienceResponse,
  SecurityAnomaly,
} from '../types/cyberResilience'

type RiskLevel = SecurityAnomaly['risk_level']
type RiskFilter = 'All' | RiskLevel

const riskOrder: RiskLevel[] = ['Critical', 'High', 'Medium', 'Low']

function numberOrZero(value: number | null | undefined): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 2,
  }).format(value)
}

function getRiskClass(level: RiskLevel): string {
  switch (level) {
    case 'Critical':
      return 'risk-critical'
    case 'High':
      return 'risk-high'
    case 'Medium':
      return 'risk-medium'
    default:
      return 'risk-low'
  }
}

function isSynthetic(source: string): boolean {
  return source.toLowerCase().includes('synthetic')
}

function validate(data: CyberResilienceResponse): string | null {
  if (
    !data ||
    !data.risk_summary ||
    !Array.isArray(data.anomalies) ||
    !Number.isFinite(data.total_events) ||
    !Number.isFinite(data.total_anomalies)
  ) {
    return 'The Cyber-Resilience API returned an incomplete response.'
  }

  const invalidAnomaly = data.anomalies.some(
    (item) =>
      !item ||
      !Number.isFinite(item.event_id) ||
      !Number.isFinite(item.risk_score) ||
      !Number.isFinite(item.anomaly_score) ||
      !Array.isArray(item.reasons),
  )

  if (invalidAnomaly) {
    return 'The API returned an anomaly with invalid values.'
  }

  return null
}

export default function CyberResiliencePage() {
  const [data, setData] = useState<CyberResilienceResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [eventCount, setEventCount] = useState(200)
  const [riskFilter, setRiskFilter] = useState<RiskFilter>('All')
  const [anomalyOnly, setAnomalyOnly] = useState(true)
  const [search, setSearch] = useState('')

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)

    try {
      const response = await cyberResilienceApi.getOverview(eventCount)
      const validationError = validate(response)

      if (validationError) {
        throw new Error(validationError)
      }

      setData(response)
    } catch (err) {
      console.error('Cyber-Resilience loading error:', err)
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load Cyber-Resilience data.',
      )
    } finally {
      setLoading(false)
    }
  }, [eventCount])

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void loadData()
    }, 0)
    return () => window.clearTimeout(timeoutId)
  }, [loadData])

  const chartData = useMemo(() => {
    if (!data) {
      return []
    }

    return [
      { name: 'Critical', count: numberOrZero(data.risk_summary.critical) },
      { name: 'High', count: numberOrZero(data.risk_summary.high) },
      { name: 'Medium', count: numberOrZero(data.risk_summary.medium) },
      { name: 'Low', count: numberOrZero(data.risk_summary.low) },
    ]
  }, [data])

  const filteredAnomalies = useMemo(() => {
    if (!data) {
      return []
    }

    const term = search.trim().toLowerCase()

    return data.anomalies.filter((item) => {
      if (riskFilter !== 'All' && item.risk_level !== riskFilter) {
        return false
      }

      if (anomalyOnly && !item.is_anomaly) {
        return false
      }

      if (!term) {
        return true
      }

      return [
        item.user,
        item.event_type,
        String(item.event_id),
        ...item.reasons,
      ]
        .join(' ')
        .toLowerCase()
        .includes(term)
    })
  }, [data, riskFilter, anomalyOnly, search])

  if (!data && loading) {
    return (
      <div className="page">
        <h1>Cyber-Resilience</h1>
        <p role="status">Loading security event analysis…</p>
      </div>
    )
  }

  if (!data && error) {
    return (
      <div className="page">
        <h1>Cyber-Resilience</h1>
        <div className="workforce-error" role="alert">
          <p>{error}</p>
          <button
            type="button"
            className="primary-button"
            onClick={() => void loadData()}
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
        <h1>Cyber-Resilience</h1>
        <p>No security event response is available.</p>
      </div>
    )
  }

  const synthetic = isSynthetic(data.data_source)

  const riskTotal =
    numberOrZero(data.risk_summary.critical) +
    numberOrZero(data.risk_summary.high) +
    numberOrZero(data.risk_summary.medium) +
    numberOrZero(data.risk_summary.low)

  const riskCountMismatch = riskTotal !== numberOrZero(data.total_events)

  const anomalyFlagMismatch =
    numberOrZero(data.total_anomalies) !==
    data.anomalies.filter((item) => item.is_anomaly).length

  return (
    <section className="page-section">
      <div className="page-header">
        <div>
          <span className="eyebrow">INTELLIGENCE MODULE</span>
          <h1>Cyber-Resilience</h1>
          <p>
            Review anomalous security events and the risk assessments returned
            by the detection service.
          </p>
        </div>

        <button
          type="button"
          className="primary-button"
          onClick={() => void loadData()}
          disabled={loading}
        >
          {loading ? 'Analyzing…' : '↻ Refresh Analysis'}
        </button>
      </div>

      {loading && data && (
        <p role="status">Refreshing security event analysis…</p>
      )}

      {error && (
        <div className="workforce-error" role="alert">
          <strong>Refresh failed.</strong> {error}
          <p>Showing the last successfully loaded results.</p>
        </div>
      )}

      <div className="info-banner">
        <strong>Reported data source:</strong> {data.data_source}
      </div>

      {synthetic && (
        <div className="workforce-error" role="note">
          <strong>Synthetic security data</strong>
          <p>
            The source is identified as synthetic. Detected anomalies are
            model outputs for the generated events, not proof that a real
            intrusion occurred. Validate detections against real logs before
            operational use.
          </p>
        </div>
      )}

      {riskCountMismatch && (
        <div className="workforce-error" role="alert">
          <strong>Risk summary mismatch</strong>
          <p>
            Risk-level counts sum to {riskTotal}, but the API reports{' '}
            {formatNumber(numberOrZero(data.total_events))} total events.
            Check whether the risk summary covers all events or only a subset.
          </p>
        </div>
      )}

      {anomalyFlagMismatch && (
        <div className="workforce-error" role="alert">
          <strong>Anomaly count mismatch</strong>
          <p>
            The API reports {formatNumber(numberOrZero(data.total_anomalies))}{' '}
            anomalies, but {data.anomalies.filter((item) => item.is_anomaly).length}{' '}
            anomaly-flagged events are present in the returned list. The list
            may be limited; verify the backend contract.
          </p>
        </div>
      )}

      <div className="stats-grid">
        <div className="stat-card">
          <span>Total Events</span>
          <strong>{formatNumber(numberOrZero(data.total_events))}</strong>
          <small>Event count reported by the API</small>
        </div>
        <div className="stat-card">
          <span>ML Anomalies</span>
          <strong>{formatNumber(numberOrZero(data.total_anomalies))}</strong>
          <small>Reported anomaly count</small>
        </div>
        <div className="stat-card">
          <span>Critical Risk</span>
          <strong>{formatNumber(numberOrZero(data.risk_summary.critical))}</strong>
          <small>Events labeled Critical by the API</small>
        </div>
        <div className="stat-card">
          <span>High Risk</span>
          <strong>{formatNumber(numberOrZero(data.risk_summary.high))}</strong>
          <small>Events labeled High by the API</small>
        </div>
      </div>

      <div className="dashboard-grid">
        <div className="dashboard-card">
          <h2>Risk Distribution</h2>
          {riskTotal === 0 ? (
            <p role="status">No risk distribution counts were returned.</p>
          ) : (
            <ResponsiveContainer width="100%" height={320}>
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" name="Events" fill="#6366f1" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="dashboard-card">
          <h2>Risk Summary</h2>
          <div className="risk-summary">
            {riskOrder.map((level) => (
              <div key={level}>
                <span>{level}</span>
                <strong>{formatNumber(numberOrZero(data.risk_summary[level.toLowerCase() as keyof typeof data.risk_summary]))}</strong>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="dashboard-card">
        <div className="page-header">
          <div>
            <h2>Security Event Explorer</h2>
            <p>
              Filter the events returned by the API. The list may be limited
              to the requested event count.
            </p>
          </div>
        </div>

        <div className="scenario-controls">
          <div className="scenario-control">
            <label htmlFor="cyber-event-count">Requested event count</label>
            <select
              id="cyber-event-count"
              value={eventCount}
              onChange={(event) => setEventCount(Number(event.target.value))}
            >
              <option value={50}>50 events</option>
              <option value={100}>100 events</option>
              <option value={200}>200 events</option>
              <option value={500}>500 events</option>
            </select>
          </div>

          <div className="scenario-control">
            <label htmlFor="cyber-risk-filter">Risk level</label>
            <select
              id="cyber-risk-filter"
              value={riskFilter}
              onChange={(event) => setRiskFilter(event.target.value as RiskFilter)}
            >
              <option value="All">All risk levels</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </div>

          <div className="scenario-control">
            <label htmlFor="cyber-search">Search events</label>
            <input
              id="cyber-search"
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="User, event type, ID, reason…"
            />
          </div>

          <div className="scenario-control">
            <label htmlFor="cyber-anomaly-only">Event filter</label>
            <select
              id="cyber-anomaly-only"
              value={anomalyOnly ? 'anomalies' : 'all'}
              onChange={(event) => setAnomalyOnly(event.target.value === 'anomalies')}
            >
              <option value="anomalies">Anomalies only</option>
              <option value="all">All returned events</option>
            </select>
          </div>
        </div>

        <p>
          Showing {filteredAnomalies.length} of {data.anomalies.length} returned
          events. This count reflects the currently loaded event list, not
          necessarily every event in the underlying system.
        </p>

        <div className="table-wrapper">
          <table>
            <thead>
              <tr>
                <th>Event ID</th>
                <th>User</th>
                <th>Event</th>
                <th>Timestamp</th>
                <th>Anomaly Flag</th>
                <th>Risk</th>
                <th>Risk Score</th>
                <th>Model Score</th>
                <th>Reasons</th>
              </tr>
            </thead>
            <tbody>
              {filteredAnomalies.length === 0 ? (
                <tr>
                  <td colSpan={9}>
                    No events match the selected filters.
                  </td>
                </tr>
              ) : (
                filteredAnomalies.map((anomaly) => (
                  <tr key={anomaly.event_id}>
                    <td>{anomaly.event_id}</td>
                    <td>{anomaly.user}</td>
                    <td>{anomaly.event_type}</td>
                    <td>
                      {Number.isNaN(new Date(anomaly.timestamp).getTime())
                        ? anomaly.timestamp
                        : new Date(anomaly.timestamp).toLocaleString()}
                    </td>
                    <td>{anomaly.is_anomaly ? 'Flagged' : 'Not flagged'}</td>
                    <td>
                      <span className={getRiskClass(anomaly.risk_level)}>
                        {anomaly.risk_level}
                      </span>
                    </td>
                    <td>{formatNumber(numberOrZero(anomaly.risk_score))}</td>
                    <td>{formatNumber(numberOrZero(anomaly.anomaly_score))}</td>
                    <td>
                      {anomaly.reasons.length > 0
                        ? anomaly.reasons.join(' • ')
                        : 'No reasons supplied'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <p className="forecast-source">
        An anomaly flag is a model output, not a confirmed security incident.
        Review event evidence and validate risk-score semantics, model
        thresholds, and false-positive rates before taking security action.
      </p>
    </section>
  )
}
