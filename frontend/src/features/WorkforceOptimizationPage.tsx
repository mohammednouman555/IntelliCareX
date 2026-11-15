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

import { workforceApi } from '../services/api'
import type {
  WorkforceAllocation,
  WorkforceOptimizationResponse,
} from '../types/workforce'

function nonNegative(value: number | null | undefined): number {
  return typeof value === 'number' && Number.isFinite(value)
    ? Math.max(0, value)
    : 0
}

function wholeNumber(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 0,
  }).format(value)
}

function isSyntheticSource(source: string): boolean {
  return source.toLowerCase().includes('synthetic')
}

function validateResponse(
  value: WorkforceOptimizationResponse,
): string | null {
  if (!value || typeof value !== 'object') {
    return 'The optimization API returned an empty or invalid response.'
  }

  if (
    typeof value.data_source !== 'string' ||
    !value.data_source.trim()
  ) {
    return 'The optimization response has an invalid data source.'
  }

  if (
    !value.summary ||
    typeof value.summary !== 'object' ||
    !Array.isArray(value.allocations) ||
    !Array.isArray(value.hospitals) ||
    !Array.isArray(value.excluded_departments)
  ) {
    return 'The optimization response is missing required summary, allocation, or hospital data.'
  }

  const summaryValues = [
    value.summary.total_required_staff,
    value.summary.total_allocated_staff,
    value.summary.total_shortage,
  ]

  if (
    !summaryValues.every(
      (item) => typeof item === 'number' && Number.isFinite(item) && item >= 0,
    )
  ) {
    return 'The optimization summary contains invalid numeric values.'
  }

  const invalidAllocation = value.allocations.some((item) => {
    if (
      !item ||
      typeof item.department !== 'string' ||
      !item.department.trim() ||
      typeof item.role !== 'string' ||
      !item.role.trim()
    ) {
      return true
    }

    const numericValues = [
      item.forecast_demand,
      item.required_staff,
      item.allocated_staff,
      item.shortage,
      item.available_pool,
    ]

    return !numericValues.every(
      (number) =>
        typeof number === 'number' &&
        Number.isFinite(number) &&
        number >= 0,
    )
  })

  if (invalidAllocation) {
    return 'The API returned an allocation with invalid or negative values.'
  }

    const invalidHospital = value.hospitals.some((hospital) => {
      if (
        !hospital ||
        typeof hospital.hospital_id !== 'string' ||
        !hospital.hospital_id.trim() ||
        typeof hospital.hospital_name !== 'string' ||
        !hospital.hospital_name.trim() ||
        !hospital.summary ||
        !Array.isArray(hospital.allocations)
      ) {
        return true
      }

      const hospitalSummaryValues = [
        hospital.summary.total_required_staff,
        hospital.summary.total_allocated_staff,
        hospital.summary.total_shortage,
      ]

      return !hospitalSummaryValues.every(
        (item) =>
          typeof item === 'number' &&
          Number.isFinite(item) &&
          item >= 0,
      )
    })

    if (invalidHospital) {
      return 'The API returned an invalid hospital optimization result.'
    }

    const invalidExcludedDepartment = value.excluded_departments.some(
      (department) =>
        !department ||
        typeof department.department !== 'string' ||
        !department.department.trim() ||
        typeof department.department_id !== 'string' ||
        !department.department_id.trim() ||
        typeof department.reason !== 'string' ||
        !department.reason.trim(),
    )

    if (invalidExcludedDepartment) {
      return 'The API returned an invalid excluded-department record.'
    }

  return null
}
function calculateShortage(item: WorkforceAllocation): number {
  return Math.max(
    nonNegative(item.required_staff) - nonNegative(item.allocated_staff),
    0,
  )
}

function EmptyState({ message }: { message: string }) {
  return (
    <div className="workforce-empty" role="status">
      <p>{message}</p>
    </div>
  )
}

export default function WorkforceOptimizationPage() {
  const [data, setData] =
    useState<WorkforceOptimizationResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const fetchOptimization = useCallback(async (): Promise<WorkforceOptimizationResponse> => {
    const result = await workforceApi.optimize()
    const validationError = validateResponse(result)

    if (validationError) {
      throw new Error(validationError)
    }

    return result
  }, [])

  useEffect(() => {
    let cancelled = false

    const loadInitialOptimization = async () => {
      try {
        const result = await fetchOptimization()

        if (!cancelled) {
          setData(result)
        }
      } catch (err) {
        if (!cancelled) {
          console.error('Workforce optimization loading error:', err)

          setError(
            err instanceof Error
              ? err.message
              : 'Unable to load workforce optimization.',
          )
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadInitialOptimization()

    return () => {
      cancelled = true
    }
  }, [fetchOptimization])

  const refreshOptimization = useCallback(async () => {
    setLoading(true)
    setError(null)

    try {
      const result = await fetchOptimization()
      setData(result)
    } catch (err) {
      console.error('Workforce optimization loading error:', err)

      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load workforce optimization.',
      )
    } finally {
      setLoading(false)
    }
  }, [fetchOptimization])

  const allocations = useMemo(
    () => data?.allocations ?? [],
    [data?.allocations],
  )

  const calculated = useMemo(() => {
    const totalRequired = allocations.reduce(
      (sum, item) => sum + nonNegative(item.required_staff),
      0,
    )

    const totalAllocated = allocations.reduce(
      (sum, item) => sum + nonNegative(item.allocated_staff),
      0,
    )

    const totalShortage = allocations.reduce(
      (sum, item) => sum + calculateShortage(item),
      0,
    )

    const totalSurplus = allocations.reduce(
      (sum, item) =>
        sum +
        Math.max(
          nonNegative(item.allocated_staff) -
            nonNegative(item.required_staff),
          0,
        ),
      0,
    )

    const totalDemand = allocations.reduce(
      (sum, item) => sum + nonNegative(item.forecast_demand),
      0,
    )

    const uniquePools = new Map<string, number>()
    for (const item of allocations) {
      const key = `${item.hospital_id ?? 'current-hospital'}:${item.role}`
      uniquePools.set(key, nonNegative(item.available_pool))
    }
    const totalAvailablePool = [...uniquePools.values()].reduce(
      (sum, count) => sum + count,
      0,
    )

    return {
      totalRequired,
      totalAllocated,
      totalShortage,
      totalSurplus,
      totalDemand,
      totalAvailablePool,
    }
  }, [allocations])

  const summaryDiscrepancies = useMemo(() => {
    if (!data) {
      return []
    }

    const discrepancies: string[] = []
    const summary = data.summary

    if (
      nonNegative(summary.total_required_staff) !==
      calculated.totalRequired
    ) {
      discrepancies.push(
        `Backend required-staff total (${wholeNumber(nonNegative(summary.total_required_staff))}) differs from the sum of allocation rows (${wholeNumber(calculated.totalRequired)}).`,
      )
    }

    if (
      nonNegative(summary.total_allocated_staff) !==
      calculated.totalAllocated
    ) {
      discrepancies.push(
        `Backend allocated-staff total (${wholeNumber(nonNegative(summary.total_allocated_staff))}) differs from the sum of allocation rows (${wholeNumber(calculated.totalAllocated)}).`,
      )
    }

    if (
      nonNegative(summary.total_shortage) !==
      calculated.totalShortage
    ) {
      discrepancies.push(
        `Backend shortage total (${wholeNumber(nonNegative(summary.total_shortage))}) differs from calculated uncovered demand (${wholeNumber(calculated.totalShortage)}).`,
      )
    }

    return discrepancies
  }, [data, calculated])

  const departmentData = useMemo(() => {
    const grouped = new Map<
      string,
      { department: string; required: number; allocated: number; shortage: number }
    >()

    for (const item of allocations) {
      const key = item.department
      const existing = grouped.get(key) ?? {
        department: key,
        required: 0,
        allocated: 0,
        shortage: 0,
      }

      existing.required += nonNegative(item.required_staff)
      existing.allocated += nonNegative(item.allocated_staff)
      existing.shortage += calculateShortage(item)
      grouped.set(key, existing)
    }

    return [...grouped.values()].sort((a, b) =>
      a.department.localeCompare(b.department),
    )
  }, [allocations])

  if (!data && loading) {
    return (
      <div className="page workforce-page">
        <div className="workforce-loading">
          <div className="loading-spinner" />
          <h2>Loading workforce optimization</h2>
          <p>Requesting the latest allocation results from the backend…</p>
        </div>
      </div>
    )
  }

  if (!data && error) {
    return (
      <div className="page workforce-page">
        <div className="workforce-error" role="alert">
          <h2>Unable to load optimization</h2>
          <p>{error}</p>
          <button
            type="button"
            className="primary-button"
            onClick={refreshOptimization}
            disabled={loading}
          >
            {loading ? 'Retrying…' : 'Try Again'}
          </button>
        </div>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="page workforce-page">
        <h1>Workforce Optimization</h1>
        <p>No optimization response is available.</p>
      </div>
    )
  }

  const synthetic = isSyntheticSource(data.data_source)
  const solverStatus = data.summary.optimization_status || 'Not reported'
  const hasAllocations = allocations.length > 0

  return (
    <div className="page workforce-page">
      <div className="page-header workforce-header">
        <div>
          <span className="eyebrow">INTELLIGENCE MODULE</span>
          <h1>Workforce Optimization</h1>
          <p>
            Review staffing requirements, allocated staff, and uncovered
            demand returned by the optimization service.
          </p>
        </div>

        <button
          type="button"
          className="primary-button"
          onClick={refreshOptimization}
          disabled={loading}
        >
          {loading ? 'Optimizing…' : '↻ Re-optimize'}
        </button>
      </div>

      {loading && data && (
        <p role="status">Refreshing optimization results…</p>
      )}

      {error && data && (
        <div className="workforce-error" role="alert">
          <strong>Refresh failed.</strong> {error}
          <p>Showing the last successfully loaded results.</p>
        </div>
      )}

      <div className="workforce-source">
        <div className="source-icon">◈</div>
        <div>
          <strong>Planning Data Source</strong>
          <span>{data.data_source || 'Source not reported by the API'}</span>
        </div>
      </div>

      {synthetic && (
        <div className="workforce-error" role="note">
          <strong>Synthetic planning data</strong>
          <p>
            These results use a data source identified as synthetic. They are
            suitable for development and workflow testing, but should not be
            treated as an operational staffing plan.
          </p>
        </div>
      )}

      {summaryDiscrepancies.length > 0 && (
        <div className="workforce-error" role="alert">
          <strong>Allocation consistency warning</strong>
          <p>
            The backend summary does not match the allocation rows. Verify the
            optimizer's aggregation logic before relying on these totals.
          </p>
          <ul>
            {summaryDiscrepancies.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="workforce-kpi-grid">
        <div className="workforce-kpi-card">
          <div className="kpi-icon kpi-blue">◎</div>
          <div className="kpi-content">
            <span>Required Staff</span>
            <strong>{wholeNumber(calculated.totalRequired)}</strong>
            <small>Sum of required staff across allocation rows</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-icon kpi-green">✓</div>
          <div className="kpi-content">
            <span>Allocated Staff</span>
            <strong>{wholeNumber(calculated.totalAllocated)}</strong>
            <small>Sum of allocated staff across allocation rows</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-icon kpi-orange">!</div>
          <div className="kpi-content">
            <span>Uncovered Requirement</span>
            <strong>{wholeNumber(calculated.totalShortage)}</strong>
            <small>Sum of max(required − allocated, 0) per row</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-icon kpi-purple">◈</div>
          <div className="kpi-content">
            <span>Solver Status</span>
            <strong className="solver-status">{solverStatus}</strong>
            <small>Reported by the optimization API</small>
          </div>
        </div>
      </div>

      <div className="workforce-kpi-grid">
        <div className="workforce-kpi-card">
          <div className="kpi-content">
            <span>Forecast Demand</span>
            <strong>{wholeNumber(calculated.totalDemand)}</strong>
            <small>Sum of demand values in allocation rows</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-content">
            <span>Unique Staff Pool</span>
            <strong>{wholeNumber(calculated.totalAvailablePool)}</strong>
            <small>
              Counts each hospital and role pool once; not a free-staff count
            </small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-content">
            <span>Surplus Across Rows</span>
            <strong>{wholeNumber(calculated.totalSurplus)}</strong>
            <small>Allocation above requirement; review role constraints</small>
          </div>
        </div>

        <div className="workforce-kpi-card">
          <div className="kpi-content">
            <span>Allocation Rows</span>
            <strong>{wholeNumber(allocations.length)}</strong>
            <small>Department and role records returned by the API</small>
          </div>
        </div>
      </div>
            <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">HOSPITAL-WISE PLANNING</span>
            <h2>Independent Hospital Results</h2>
            <p>
              Each hospital is optimized using its own staff pool.
              Staff are not transferred between hospitals.
            </p>
          </div>
        </div>

        {data.hospitals.length === 0 ? (
          <EmptyState message="No hospital-wise optimization results are available." />
        ) : (
          data.hospitals.map((hospital) => (
            <div
              className="workforce-card"
              key={hospital.hospital_id}
            >
              <div className="workforce-card-header">
                <div>
                  <h2>{hospital.hospital_name}</h2>
                  <p>
                    {hospital.hospital_city || 'City not specified'}
                  </p>
                </div>
                <span className="optimal-badge">
                  {hospital.summary.optimization_status}
                </span>
              </div>

              <div className="workforce-kpi-grid">
                <div className="workforce-kpi-card">
                  <div className="kpi-content">
                    <span>Required Staff</span>
                    <strong>
                      {wholeNumber(hospital.summary.total_required_staff)}
                    </strong>
                  </div>
                </div>

                <div className="workforce-kpi-card">
                  <div className="kpi-content">
                    <span>Allocated Staff</span>
                    <strong>
                      {wholeNumber(hospital.summary.total_allocated_staff)}
                    </strong>
                  </div>
                </div>

                <div className="workforce-kpi-card">
                  <div className="kpi-content">
                    <span>Staff Shortage</span>
                    <strong>
                      {wholeNumber(hospital.summary.total_shortage)}
                    </strong>
                  </div>
                </div>
              </div>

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
                    {hospital.allocations.map((item, index) => (
                      <tr
                        key={`${hospital.hospital_id}-${item.department}-${item.role}-${index}`}
                      >
                        <td><strong>{item.department}</strong></td>
                        <td>
                          <span className="role-badge">{item.role}</span>
                        </td>
                        <td>{wholeNumber(item.required_staff)}</td>
                        <td>{wholeNumber(item.available_pool)}</td>
                        <td>{wholeNumber(item.allocated_staff)}</td>
                        <td>{wholeNumber(item.shortage)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))
        )}
      </section>

      {data.excluded_departments.length > 0 && (
        <section className="workforce-card">
          <div className="workforce-card-header">
            <div>
              <span className="section-label">DATA SCOPE</span>
              <h2>Excluded Departments</h2>
              <p>
                These departments were not included because they lack
                a hospital assignment.
              </p>
            </div>
          </div>

          <ul>
            {data.excluded_departments.map((item) => (
              <li key={item.department_id}>
                <strong>{item.department}</strong>: {item.reason}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">RESOURCE PLANNING</span>
            <h2>Department Staffing</h2>
            <p>
              Required and allocated staffing levels, with uncovered requirements
              shown separately for each department.
            </p>
          </div>
        </div>

        {departmentData.length > 0 ? (
          <div className="workforce-chart">
            <ResponsiveContainer width="100%" height={360}>
              <BarChart
                data={departmentData}
                margin={{ top: 10, right: 20, left: 0, bottom: 10 }}
                barGap={8}
              >
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="department" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Legend />
                <Bar
                  dataKey="required"
                  name="Required"
                  fill="#6366f1"
                  radius={[5, 5, 0, 0]}
                />
                <Bar
                  dataKey="allocated"
                  name="Allocated"
                  fill="#10b981"
                  radius={[5, 5, 0, 0]}
                />
                <Bar
                  dataKey="shortage"
                  name="Uncovered requirement"
                  fill="#d97706"
                  radius={[5, 5, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyState message="No allocation rows were returned. No staffing requirement can be inferred from an empty result." />
        )}
      </section>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">OPTIMIZATION RESULT</span>
            <h2>Workforce Allocation Details</h2>
            <p>
              Values are shown per department and role. Shortage is recalculated
              from required and allocated staff for consistency.
            </p>
          </div>
          <span className="optimal-badge">{solverStatus}</span>
        </div>

        <div className="workforce-table-wrapper">
          <table className="workforce-table">
            <thead>
              <tr>
                <th>Department</th>
                <th>Role</th>
                <th>Forecast Demand</th>
                <th>Required</th>
                <th>Available Pool</th>
                <th>Allocated</th>
                <th>Calculated Shortage</th>
                <th>API Shortage</th>
              </tr>
            </thead>
            <tbody>
              {!hasAllocations ? (
                <tr>
                  <td colSpan={8}>
                    No allocation rows are available for display.
                  </td>
                </tr>
              ) : (
                allocations.map((item, index) => {
                  const shortage = calculateShortage(item)
                  const apiShortage = nonNegative(item.shortage)
                  const mismatch = Math.abs(shortage - apiShortage) > 0.000001

                  return (
                    <tr key={`${item.department}-${item.role}-${index}`}>
                      <td>
                        <strong>{item.department}</strong>
                      </td>
                      <td>
                        <span className="role-badge">{item.role}</span>
                      </td>
                      <td>{wholeNumber(nonNegative(item.forecast_demand))}</td>
                      <td>{wholeNumber(nonNegative(item.required_staff))}</td>
                      <td>{wholeNumber(nonNegative(item.available_pool))}</td>
                      <td>
                        <strong className="allocated-value">
                          {wholeNumber(nonNegative(item.allocated_staff))}
                        </strong>
                      </td>
                      <td>
                        {shortage > 0 ? (
                          <span className="shortage-badge">
                            {wholeNumber(shortage)}
                          </span>
                        ) : (
                          <span className="no-shortage-badge">0</span>
                        )}
                      </td>
                      <td>
                        {mismatch ? (
                          <span className="shortage-badge">
                            {wholeNumber(apiShortage)} (mismatch)
                          </span>
                        ) : (
                          wholeNumber(apiShortage)
                        )}
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="workforce-card">
        <h2>How to interpret these results</h2>
        <ul>
          <li>
            Required and allocated totals are calculated from the rows returned
            by the API.
          </li>
          <li>
            A row's calculated shortage is the larger of zero and required staff
            minus allocated staff.
          </li>
          <li>
            The available-pool column is shown as supplied by the API. If the
            same pool is shared across multiple rows, summing it does not
            necessarily represent unique staff members.
          </li>
          <li>
            Solver status is displayed as reported by the backend; the UI does
            not independently prove that the optimization constraints were
            satisfied.
          </li>
          <li>
            Confirm that the backend's forecast source, staffing rules, role
            eligibility, and working-hour constraints are appropriate before
            using results for real staffing decisions.
          </li>
        </ul>
      </section>
    </div>
  )
}
