
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  appointmentApi,
  bedApi,
  departmentApi,
  staffApi,
} from '../../services/api'
import type {
  Appointment,
  Bed,
  Department,
  DepartmentInput,
  Staff,
} from '../../types/hospital'

type DepartmentForm = {
  name: string
  code: string
  description: string
  capacity: string
  hospital_id: string
}

const emptyForm: DepartmentForm = {
  name: '',
  code: '',
  description: '',
  capacity: '0',
  hospital_id: '',
}

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : 'Something went wrong. Please try again.'
}

function numberFormat(value: number): string {
  return new Intl.NumberFormat('en-IN').format(value)
}

export default function DepartmentsPage() {
  const [departments, setDepartments] = useState<Department[]>([])
  const [staff, setStaff] = useState<Staff[]>([])
  const [beds, setBeds] = useState<Bed[]>([])
  const [appointments, setAppointments] = useState<Appointment[]>([])

  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const [formOpen, setFormOpen] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [form, setForm] = useState<DepartmentForm>(emptyForm)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const [departmentRows, staffRows, bedRows, appointmentRows] =
        await Promise.all([
          departmentApi.list(),
          staffApi.list(),
          bedApi.list(),
          appointmentApi.list(),
        ])

      setDepartments(departmentRows)
      setStaff(staffRows)
      setBeds(bedRows)
      setAppointments(appointmentRows)
    } catch (err: unknown) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void loadData()
    }, 0)
    return () => window.clearTimeout(timeoutId)
  }, [loadData])

  const filteredDepartments = useMemo(() => {
    const term = search.trim().toLowerCase()

    if (!term) return departments

    return departments.filter((department) =>
      [
        department.name,
        department.code,
        department.description ?? '',
      ].some((value) => value.toLowerCase().includes(term)),
    )
  }, [departments, search])

  const totalCapacity = departments.reduce(
    (sum, department) => sum + department.capacity,
    0,
  )

  const departmentsWithStaff = new Set(
    staff.map((member) => member.department_id),
  ).size

  const departmentsWithBeds = new Set(
    beds.map((bed) => bed.department_id),
  ).size

  function openCreateForm() {
    setEditingId(null)
    setForm(emptyForm)
    setNotice('')
    setError('')
    setFormOpen(true)
  }

  function openEditForm(department: Department) {
    setEditingId(department.id)
    setForm({
      name: department.name,
      code: department.code,
      description: department.description ?? '',
      capacity: String(department.capacity),
      hospital_id: department.hospital_id ?? '',
    })
    setNotice('')
    setError('')
    setFormOpen(true)
  }

  function closeForm() {
    if (saving) return
    setFormOpen(false)
    setEditingId(null)
    setForm(emptyForm)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')

    const capacity = Number(form.capacity)

    if (!Number.isInteger(capacity) || capacity < 0) {
      setError('Capacity must be a non-negative whole number.')
      setSaving(false)
      return
    }

    const payload: DepartmentInput = {
      name: form.name.trim(),
      code: form.code.trim().toUpperCase(),
      description: form.description.trim() || null,
      capacity,
      hospital_id: form.hospital_id.trim() || null,
    }

    try {
      if (editingId) {
        await departmentApi.update(editingId, payload)
        setNotice('Department updated successfully.')
      } else {
        await departmentApi.create(payload)
        setNotice('Department created successfully.')
      }

      setFormOpen(false)
      setEditingId(null)
      setForm(emptyForm)

      await loadData()
    } catch (err: unknown) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(department: Department) {
    const linkedStaff = staff.filter(
      (member) => member.department_id === department.id,
    ).length

    const linkedBeds = beds.filter(
      (bed) => bed.department_id === department.id,
    ).length

    const linkedAppointments = appointments.filter(
      (appointment) => appointment.department_id === department.id,
    ).length

    if (linkedStaff + linkedBeds + linkedAppointments > 0) {
      setError(
        `Cannot delete ${department.name}: it has ${linkedStaff} staff record(s), ${linkedBeds} bed record(s), and ${linkedAppointments} appointment record(s). Reassign those records first.`,
      )
      setNotice('')
      return
    }

    const confirmed = window.confirm(
      `Delete department "${department.name}" (${department.code})? This action cannot be undone.`,
    )

    if (!confirmed) return

    setError('')
    setNotice('')

    try {
      await departmentApi.delete(department.id)
      setNotice(`${department.name} was deleted successfully.`)
      await loadData()
    } catch (err: unknown) {
      setError(
        `${errorMessage(err)} If this department is referenced by other records, reassign those records before deleting it.`,
      )
    }
  }

  function departmentStaffCount(id: string) {
    return staff.filter((member) => member.department_id === id).length
  }

  function departmentBedCount(id: string) {
    return beds.filter((bed) => bed.department_id === id).length
  }

  function departmentAppointmentCount(id: string) {
    return appointments.filter(
      (appointment) => appointment.department_id === id,
    ).length
  }

  return (
    <section className="page departments-page">
      <div className="page-header departments-header">
        <div>
          <span className="section-label">HOSPITAL ADMINISTRATION</span>
          <h1>Department Management</h1>
          <p>
            Manage hospital departments, capacity, and their operational
            relationships.
          </p>
        </div>

        <button
          className="primary-button"
          type="button"
          onClick={openCreateForm}
        >
          + Add Department
        </button>
      </div>

      {error && (
        <div className="departments-alert departments-alert-error" role="alert">
          <strong>Action needed</strong>
          <p>{error}</p>
          <button
            type="button"
            className="departments-dismiss"
            onClick={() => setError('')}
          >
            Dismiss
          </button>
        </div>
      )}

      {notice && (
        <div className="departments-alert departments-alert-success" role="status">
          {notice}
          <button
            type="button"
            className="departments-dismiss"
            onClick={() => setNotice('')}
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="departments-metrics">
        <article className="departments-metric">
          <span>Total Departments</span>
          <strong>{numberFormat(departments.length)}</strong>
          <small>Registered departments</small>
        </article>

        <article className="departments-metric">
          <span>Combined Capacity</span>
          <strong>{numberFormat(totalCapacity)}</strong>
          <small>Configured department capacity</small>
        </article>

        <article className="departments-metric">
          <span>Departments with Staff</span>
          <strong>{numberFormat(departmentsWithStaff)}</strong>
          <small>Departments with assigned staff</small>
        </article>

        <article className="departments-metric">
          <span>Departments with Beds</span>
          <strong>{numberFormat(departmentsWithBeds)}</strong>
          <small>Departments with registered beds</small>
        </article>
      </div>

      {formOpen && (
        <section className="card departments-form-card">
          <div className="card-header">
            <div>
              <h2>{editingId ? 'Edit Department' : 'Create Department'}</h2>
              <p>
                {editingId
                  ? 'Update the department details.'
                  : 'Register a department in the hospital directory.'}
              </p>
            </div>

            <button
              type="button"
              className="secondary-button"
              onClick={closeForm}
              disabled={saving}
            >
              Close
            </button>
          </div>

          <form className="departments-form" onSubmit={handleSubmit}>
            <div className="departments-field">
              <label htmlFor="department-name">Department name *</label>
              <input
                id="department-name"
                value={form.name}
                onChange={(event) =>
                  setForm((previous) => ({
                    ...previous,
                    name: event.target.value,
                  }))
                }
                placeholder="e.g. Emergency"
                minLength={2}
                maxLength={100}
                required
              />
            </div>

            <div className="departments-field">
              <label htmlFor="department-code">Department code *</label>
              <input
                id="department-code"
                value={form.code}
                onChange={(event) =>
                  setForm((previous) => ({
                    ...previous,
                    code: event.target.value.toUpperCase(),
                  }))
                }
                placeholder="e.g. ER"
                minLength={2}
                maxLength={30}
                required
              />
            </div>

            <div className="departments-field">
              <label htmlFor="department-capacity">Capacity *</label>
              <input
                id="department-capacity"
                type="number"
                min="0"
                step="1"
                value={form.capacity}
                onChange={(event) =>
                  setForm((previous) => ({
                    ...previous,
                    capacity: event.target.value,
                  }))
                }
                required
              />
              <small>
                Use the capacity definition adopted by your hospital.
              </small>
            </div>

            <div className="departments-field">
              <label htmlFor="department-hospital">
                Hospital ID (optional)
              </label>
              <input
                id="department-hospital"
                value={form.hospital_id}
                onChange={(event) =>
                  setForm((previous) => ({
                    ...previous,
                    hospital_id: event.target.value,
                  }))
                }
                placeholder="Existing hospital UUID"
              />
              <small>
                Leave blank if this department is not linked to a hospital
                record.
              </small>
            </div>

            <div className="departments-field departments-field-wide">
              <label htmlFor="department-description">Description</label>
              <textarea
                id="department-description"
                value={form.description}
                onChange={(event) =>
                  setForm((previous) => ({
                    ...previous,
                    description: event.target.value,
                  }))
                }
                placeholder="Describe the department's services and responsibilities."
                maxLength={500}
                rows={3}
              />
            </div>

            <div className="departments-form-actions">
              <button
                type="button"
                className="secondary-button"
                onClick={closeForm}
                disabled={saving}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="primary-button"
                disabled={saving}
              >
                {saving
                  ? 'Saving...'
                  : editingId
                    ? 'Save Changes'
                    : 'Create Department'}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card departments-directory">
        <div className="card-header departments-directory-header">
          <div>
            <h2>Department Directory</h2>
            <p>
              Search and manage department records and their linked resources.
            </p>
          </div>

          <button
            type="button"
            className="secondary-button"
            onClick={() => void loadData()}
            disabled={loading}
          >
            {loading ? 'Loading...' : '↻ Refresh'}
          </button>
        </div>

        <div className="departments-search">
          <input
            type="search"
            aria-label="Search departments"
            placeholder="Search by department name, code, or description..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <span>
            {numberFormat(filteredDepartments.length)} result(s)
          </span>
        </div>

        {loading ? (
          <div className="departments-empty-state" role="status">
            Loading department records...
          </div>
        ) : filteredDepartments.length === 0 ? (
          <div className="departments-empty-state">
            <h3>
              {departments.length === 0
                ? 'No departments registered yet'
                : 'No matching departments'}
            </h3>
            <p>
              {departments.length === 0
                ? 'Create your first department to start organizing staff, beds, and appointments.'
                : 'Try another search term.'}
            </p>
            {departments.length === 0 && (
              <button
                type="button"
                className="primary-button"
                onClick={openCreateForm}
              >
                + Create First Department
              </button>
            )}
          </div>
        ) : (
          <div className="departments-table-wrapper">
            <table className="departments-table">
              <thead>
                <tr>
                  <th>Department</th>
                  <th>Code</th>
                  <th>Capacity</th>
                  <th>Staff</th>
                  <th>Beds</th>
                  <th>Appointments</th>
                  <th>Hospital ID</th>
                  <th>Actions</th>
                </tr>
              </thead>

              <tbody>
                {filteredDepartments.map((department) => (
                  <tr key={department.id}>
                    <td>
                      <strong>{department.name}</strong>
                      <small className="departments-description">
                        {department.description || 'No description provided'}
                      </small>
                    </td>
                    <td>
                      <span className="departments-code">
                        {department.code}
                      </span>
                    </td>
                    <td>{numberFormat(department.capacity)}</td>
                    <td>{numberFormat(departmentStaffCount(department.id))}</td>
                    <td>{numberFormat(departmentBedCount(department.id))}</td>
                    <td>
                      {numberFormat(
                        departmentAppointmentCount(department.id),
                      )}
                    </td>
                    <td className="departments-id">
                      {department.hospital_id || 'Not linked'}
                    </td>
                    <td>
                      <div className="departments-row-actions">
                        <button
                          type="button"
                          className="secondary-button"
                          onClick={() => openEditForm(department)}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="danger-button"
                          onClick={() => void handleDelete(department)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <p className="departments-data-note">
          Department records are loaded from the IntelliCareX backend.
          Relationship counts are based on the records returned by the
          corresponding APIs.
        </p>
      </section>
    </section>
  )
}
