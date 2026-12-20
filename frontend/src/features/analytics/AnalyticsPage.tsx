
import { useCallback, useEffect, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { analyticsApi } from '../../services/api'
import type { AnalyticsOverview } from '../../types/analytics'

const APPOINTMENT_COLORS = ['#4f46e5', '#059669', '#d97706', '#64748b']
const ADMISSION_COLORS = ['#4f46e5', '#0d9488', '#64748b']
const STAFF_COLORS = ['#4f46e5', '#0d9488', '#d97706', '#7c3aed', '#64748b']

function safeNumber(value: number | null | undefined): number {
  return typeof value === 'number' && Number.isFinite(value)
    ? Math.max(value, 0)
    : 0
}

function formatCount(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 0,
  }).format(safeNumber(value))
}

function formatPercent(value: number): string {
  return `${safeNumber(value).toFixed(1)}%`
}

function EmptyChart({ message }: { message: string }) {
  return (
    <div className="chart-container" role="status">
      <p>{message}</p>
    </div>
  )
}

export default function AnalyticsPage() {
  const [analytics, setAnalytics] = useState<AnalyticsOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadAnalytics = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const result = await analyticsApi.overview()
      setAnalytics(result)
    } catch (err) {
      console.error('Analytics loading error:', err)
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load analytics data.',
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void loadAnalytics()
    }, 0)
    return () => window.clearTimeout(timeoutId)
  }, [loadAnalytics])

  if (!analytics && loading) {
    return (
      <div className="page">
        <h1>Analytics</h1>
        <p role="status">Loading analytics from the hospital database…</p>
      </div>
    )
  }

  if (!analytics && error) {
    return (
      <div className="page">
        <div className="page-header">
          <div>
            <h1>Analytics</h1>
            <p>The analytics data could not be loaded.</p>
          </div>
          <button
            type="button"
            className="primary-button"
            onClick={() => void loadAnalytics()}
            disabled={loading}
          >
            {loading ? 'Retrying…' : 'Retry'}
          </button>
        </div>
        <p role="alert">{error}</p>
      </div>
    )
  }

  if (!analytics) {
    return (
      <div className="page">
        <h1>Analytics</h1>
        <p>No analytics response is available.</p>
      </div>
    )
  }

  const appointmentKnownTotal =
    safeNumber(analytics.scheduled_appointments) +
    safeNumber(analytics.completed_appointments) +
    safeNumber(analytics.cancelled_appointments)

  const appointmentOther = Math.max(
    safeNumber(analytics.total_appointments) - appointmentKnownTotal,
    0,
  )

  const appointmentData = [
    { name: 'Scheduled', value: safeNumber(analytics.scheduled_appointments) },
    { name: 'Completed', value: safeNumber(analytics.completed_appointments) },
    { name: 'Cancelled', value: safeNumber(analytics.cancelled_appointments) },
    ...(appointmentOther > 0
      ? [{ name: 'Other statuses', value: appointmentOther }]
      : []),
  ]

  const admissionKnownTotal =
    safeNumber(analytics.active_admissions) +
    safeNumber(analytics.discharged_admissions)

  const admissionOther = Math.max(
    safeNumber(analytics.total_admissions) - admissionKnownTotal,
    0,
  )

  const admissionData = [
    { name: 'Active', value: safeNumber(analytics.active_admissions) },
    { name: 'Discharged', value: safeNumber(analytics.discharged_admissions) },
    ...(admissionOther > 0
      ? [{ name: 'Other statuses', value: admissionOther }]
      : []),
  ]

  const departmentData = analytics.departments.map((department) => ({
    name: department.department_code || department.department_name,
    department: department.department_name,
    utilization: safeNumber(department.utilization_percentage),
  }))

  const staffData = analytics.staff_distribution.map((item) => ({
    name: item.role || 'Unspecified',
    value: safeNumber(item.count),
  }))

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <span className="eyebrow">INTELLIGENCE MODULE</span>
          <h1>Analytics</h1>
          <p>
            Hospital metrics calculated from the current database records.
          </p>
        </div>

        <button
          type="button"
          className="primary-button"
          onClick={() => void loadAnalytics()}
          disabled={loading}
        >
          {loading ? 'Refreshing…' : '↻ Refresh Analytics'}
        </button>
      </div>

      {error && (
        <div role="alert" className="workforce-error">
          <strong>Refresh failed.</strong> {error}
          <p>The figures below are the last successfully loaded results.</p>
        </div>
      )}

      {loading && analytics && (
        <p role="status">Refreshing analytics data…</p>
      )}

      <p className="forecast-source">
        <strong>Metric definitions:</strong>{' '}
        Bed utilization = occupied registered beds ÷ total registered beds.
        Department capacity is a separate configured value and is not used as
        the bed-utilization denominator.
      </p>

      <div className="stats-grid">
        <div className="stat-card">
          <span>Total Patients</span>
          <strong>{formatCount(analytics.total_patients)}</strong>
          <small>Patient records in the database</small>
        </div>

        <div className="stat-card">
          <span>Total Appointments</span>
          <strong>{formatCount(analytics.total_appointments)}</strong>
          <small>All appointment statuses</small>
        </div>

        <div className="stat-card">
          <span>Total Admissions</span>
          <strong>{formatCount(analytics.total_admissions)}</strong>
          <small>All admission statuses</small>
        </div>

        <div className="stat-card">
          <span>Registered Bed Utilization</span>
          <strong>
            {formatPercent(analytics.overall_bed_utilization_percentage)}
          </strong>
          <small>
            {formatCount(analytics.occupied_beds)} occupied of{' '}
            {formatCount(analytics.total_beds)} registered beds
          </small>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <span>Registered Beds</span>
          <strong>{formatCount(analytics.total_beds)}</strong>
        </div>

        <div className="stat-card">
          <span>Available Beds</span>
          <strong>{formatCount(analytics.available_beds)}</strong>
          <small>Bed status: Available</small>
        </div>

        <div className="stat-card">
          <span>Occupied Beds</span>
          <strong>{formatCount(analytics.occupied_beds)}</strong>
          <small>Bed status: Occupied</small>
        </div>

        <div className="stat-card">
          <span>Registered Departments</span>
          <strong>{formatCount(analytics.departments.length)}</strong>
          <small>Departments returned by the API</small>
        </div>
      </div>

      <div className="analytics-grid">
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Appointment Status</h2>
              <p>Counts grouped by recorded appointment status.</p>
            </div>
          </div>

          {appointmentData.some((item) => item.value > 0) ? (
            <div className="chart-container">
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={appointmentData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis allowDecimals={false} />
                  <Tooltip formatter={(value) => formatCount(Number(value))} />
                  <Bar dataKey="value" name="Appointments">
                    {appointmentData.map((item, index) => (
                      <Cell
                        key={item.name}
                        fill={APPOINTMENT_COLORS[index % APPOINTMENT_COLORS.length]}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyChart message="No appointments are recorded yet." />
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Admission Status</h2>
              <p>Active, discharged, and any other recorded statuses.</p>
            </div>
          </div>

          {admissionData.some((item) => item.value > 0) ? (
            <div className="chart-container">
              <ResponsiveContainer width="100%" height={280}>
                <PieChart>
                  <Pie
                    data={admissionData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={85}
                    label
                  >
                    {admissionData.map((item, index) => (
                      <Cell
                        key={item.name}
                        fill={ADMISSION_COLORS[index % ADMISSION_COLORS.length]}
                      />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value) => formatCount(Number(value))} />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyChart message="No admissions are recorded yet." />
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Department Bed Utilization</h2>
              <p>
                Occupied registered beds divided by registered beds in each
                department.
              </p>
            </div>
          </div>

          {departmentData.length > 0 ? (
            <div className="chart-container">
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={departmentData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis domain={[0, 100]} unit="%" />
                  <Tooltip
                    formatter={(value) => formatPercent(Number(value))}
                    labelFormatter={(label) => `Department: ${label}`}
                  />
                  <Bar
                    dataKey="utilization"
                    name="Registered-bed utilization"
                    fill="#4f46e5"
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyChart message="No departments are registered yet." />
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Staff Distribution</h2>
              <p>Staff records grouped by role.</p>
            </div>
          </div>

          {staffData.some((item) => item.value > 0) ? (
            <div className="chart-container">
              <ResponsiveContainer width="100%" height={300}>
                <PieChart>
                  <Pie
                    data={staffData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={85}
                    label
                  >
                    {staffData.map((item, index) => (
                      <Cell
                        key={item.name}
                        fill={STAFF_COLORS[index % STAFF_COLORS.length]}
                      />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value) => formatCount(Number(value))} />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyChart message="No staff records are available." />
          )}
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Department Performance</h2>
            <p>
              Configured capacity and registered bed counts are shown
              separately. A department with no registered beds has no
              measurable registered-bed utilization.
            </p>
          </div>
        </div>

        <div className="workforce-table-wrapper">
          <table className="workforce-table">
            <thead>
              <tr>
                <th>Department</th>
                <th>Code</th>
                <th>Configured Capacity</th>
                <th>Registered Beds</th>
                <th>Occupied</th>
                <th>Available</th>
                <th>Utilization</th>
              </tr>
            </thead>
            <tbody>
              {analytics.departments.length === 0 ? (
                <tr>
                  <td colSpan={7}>No departments are registered.</td>
                </tr>
              ) : (
                analytics.departments.map((department) => (
                  <tr key={department.department_id}>
                    <td>
                      <strong>{department.department_name}</strong>
                    </td>
                    <td>{department.department_code}</td>
                    <td>{formatCount(department.capacity)}</td>
                    <td>{formatCount(department.total_beds)}</td>
                    <td>{formatCount(department.occupied_beds)}</td>
                    <td>{formatCount(department.available_beds)}</td>
                    <td>
                      {department.total_beds > 0
                        ? formatPercent(department.utilization_percentage)
                        : 'N/A — no registered beds'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <p className="forecast-source">
        These values reflect the latest successful API response. Refresh after
        changing hospital records to fetch the latest database state.
      </p>
    </div>
  )
}
