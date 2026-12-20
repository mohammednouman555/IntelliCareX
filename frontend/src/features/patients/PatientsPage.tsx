
import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { patientApi } from '../../services/api'
import type { Patient, PatientInput } from '../../types/hospital'

const emptyForm: PatientInput = {
  patient_code: '',
  full_name: '',
  date_of_birth: '',
  gender: '',
  phone: '',
  department: '',
  status: 'Registered',
}

const departments = [
  'Emergency',
  'Cardiology',
  'Neurology',
  'Orthopedics',
  'General Medicine',
  'Pediatrics',
  'Other',
]

const statuses = [
  'Registered',
  'Admitted',
  'Under Observation',
  'Discharged',
]

function PatientsPage() {
  const [patients, setPatients] = useState<Patient[]>([])
  const [form, setForm] = useState<PatientInput>(emptyForm)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const inputStyle = {
    width: '100%',
    padding: '10px 12px',
    border: '1px solid #d8dee9',
    borderRadius: '8px',
    background: '#ffffff',
    color: '#182230',
    minWidth: 0,
  } as const

  const labelStyle = {
    display: 'block',
    marginBottom: '6px',
    fontSize: '13px',
    fontWeight: 600,
    color: '#475467',
  } as const

  const buttonStyle = {
    padding: '10px 14px',
    border: 'none',
    borderRadius: '8px',
    cursor: 'pointer',
    fontWeight: 600,
  } as const

  const loadPatients = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const records = await patientApi.list(search, statusFilter)
      setPatients(records)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not load patient records.',
      )
    } finally {
      setLoading(false)
    }
  }, [search, statusFilter])

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void loadPatients()
    }, 0)
    return () => window.clearTimeout(timeoutId)
  }, [loadPatients])

  function updateField(field: keyof PatientInput, value: string) {
    setForm((current) => ({ ...current, [field]: value }))
  }

  function resetForm() {
    setForm(emptyForm)
    setEditingId(null)
  }

  function startEditing(patient: Patient) {
    setEditingId(patient.id)
    setForm({
      patient_code: patient.patient_code,
      full_name: patient.full_name,
      date_of_birth: patient.date_of_birth,
      gender: patient.gender,
      phone: patient.phone ?? '',
      department: patient.department,
      status: patient.status,
    })
    setError('')
    setNotice('')
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')

    const successMessage = editingId
      ? 'Patient record updated successfully.'
      : 'Patient registered successfully.'

    try {
      if (editingId) {
        await patientApi.update(editingId, form)
      } else {
        await patientApi.create(form)
      }

      resetForm()
      setNotice(successMessage)
      await loadPatients()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not save the patient record.',
      )
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(patient: Patient) {
    const confirmed = window.confirm(
      `Delete the record for ${patient.full_name}? This cannot be undone.`,
    )

    if (!confirmed) return

    setDeletingId(patient.id)
    setError('')
    setNotice('')

    try {
      await patientApi.delete(patient.id)

      if (editingId === patient.id) {
        resetForm()
      }

      setNotice('Patient record deleted successfully.')
      await loadPatients()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not delete the patient record.',
      )
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div style={{ display: 'grid', gap: '20px' }}>
      {error && (
        <div
          role="alert"
          style={{
            padding: '12px 16px',
            borderRadius: '8px',
            background: '#fff0f0',
            color: '#a61b1b',
          }}
        >
          {error}
        </div>
      )}

      {notice && (
        <div
          role="status"
          style={{
            padding: '12px 16px',
            borderRadius: '8px',
            background: '#ecfdf3',
            color: '#067647',
          }}
        >
          {notice}
        </div>
      )}

      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>{editingId ? 'Edit Patient' : 'Register Patient'}</h2>
            <p>
              {editingId
                ? 'Update the selected patient record.'
                : 'Add a new patient to hospital records.'}
            </p>
          </div>
          <span className="module-status">Patient Management</span>
        </div>

        <form onSubmit={handleSubmit}>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
              gap: '16px',
            }}
          >
            <label>
              <span style={labelStyle}>Patient ID *</span>
              <input
                style={inputStyle}
                value={form.patient_code}
                onChange={(event) =>
                  updateField('patient_code', event.target.value)
                }
                placeholder="e.g. PT-1005"
                maxLength={30}
                required
              />
            </label>

            <label>
              <span style={labelStyle}>Full Name *</span>
              <input
                style={inputStyle}
                value={form.full_name}
                onChange={(event) =>
                  updateField('full_name', event.target.value)
                }
                placeholder="Enter full name"
                maxLength={150}
                required
              />
            </label>

            <label>
              <span style={labelStyle}>Date of Birth *</span>
              <input
                style={inputStyle}
                type="date"
                value={form.date_of_birth}
                max={new Date().toISOString().slice(0, 10)}
                onChange={(event) =>
                  updateField('date_of_birth', event.target.value)
                }
                required
              />
            </label>

            <label>
              <span style={labelStyle}>Gender *</span>
              <select
                style={inputStyle}
                value={form.gender}
                onChange={(event) =>
                  updateField('gender', event.target.value)
                }
                required
              >
                <option value="">Select gender</option>
                <option value="Female">Female</option>
                <option value="Male">Male</option>
                <option value="Other">Other</option>
                <option value="Prefer not to say">
                  Prefer not to say
                </option>
              </select>
            </label>

            <label>
              <span style={labelStyle}>Phone</span>
              <input
                style={inputStyle}
                type="tel"
                value={form.phone ?? ''}
                onChange={(event) =>
                  updateField('phone', event.target.value)
                }
                placeholder="Optional phone number"
                maxLength={20}
              />
            </label>

            <label>
              <span style={labelStyle}>Department *</span>
              <select
                style={inputStyle}
                value={form.department}
                onChange={(event) =>
                  updateField('department', event.target.value)
                }
                required
              >
                <option value="">Select department</option>
                {departments.map((department) => (
                  <option key={department} value={department}>
                    {department}
                  </option>
                ))}
              </select>
            </label>

            <label>
              <span style={labelStyle}>Status *</span>
              <select
                style={inputStyle}
                value={form.status}
                onChange={(event) =>
                  updateField('status', event.target.value)
                }
                required
              >
                {statuses.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              gap: '10px',
              marginTop: '20px',
            }}
          >
            <button
              type="submit"
              disabled={saving}
              style={{
                ...buttonStyle,
                background: '#3157c8',
                color: '#ffffff',
                opacity: saving ? 0.7 : 1,
              }}
            >
              {saving
                ? 'Saving...'
                : editingId
                  ? 'Save Changes'
                  : 'Register Patient'}
            </button>

            {editingId && (
              <button
                type="button"
                onClick={resetForm}
                style={{
                  ...buttonStyle,
                  background: '#eef2f7',
                  color: '#344054',
                }}
              >
                Cancel Edit
              </button>
            )}
          </div>
        </form>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Patient Records</h2>
            <p>Search, filter, edit, and manage patient records.</p>
          </div>
          <span className="module-status">
            {patients.length} records
          </span>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            gap: '12px',
            marginBottom: '18px',
          }}
        >
          <label>
            <span style={labelStyle}>Search by name or patient ID</span>
            <input
              style={inputStyle}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search patients..."
            />
          </label>

          <label>
            <span style={labelStyle}>Filter by status</span>
            <select
              style={inputStyle}
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
            >
              <option value="">All statuses</option>
              {statuses.map((status) => (
                <option key={status} value={status}>
                  {status}
                </option>
              ))}
            </select>
          </label>
        </div>

        {loading ? (
          <p>Loading patient records...</p>
        ) : patients.length === 0 ? (
          <p>
            No patient records found. Register a patient to get started.
          </p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table
              style={{
                width: '100%',
                borderCollapse: 'collapse',
                textAlign: 'left',
              }}
            >
              <thead>
                <tr>
                  {[
                    'Patient ID',
                    'Name',
                    'Date of Birth',
                    'Department',
                    'Status',
                    'Actions',
                  ].map((heading) => (
                    <th
                      key={heading}
                      style={{
                        padding: '13px 12px',
                        borderBottom: '1px solid #e5eaf2',
                        color: '#667085',
                        fontSize: '13px',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>

              <tbody>
                {patients.map((patient) => (
                  <tr key={patient.id}>
                    <td
                      style={{
                        padding: '14px 12px',
                        borderBottom: '1px solid #eef1f6',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {patient.patient_code}
                    </td>

                    <td
                      style={{
                        padding: '14px 12px',
                        borderBottom: '1px solid #eef1f6',
                      }}
                    >
                      <strong>{patient.full_name}</strong>
                      <div
                        style={{
                          color: '#667085',
                          fontSize: '12px',
                          marginTop: '4px',
                        }}
                      >
                        {patient.gender}
                        {patient.phone ? ` · ${patient.phone}` : ''}
                      </div>
                    </td>

                    <td
                      style={{
                        padding: '14px 12px',
                        borderBottom: '1px solid #eef1f6',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {patient.date_of_birth}
                    </td>

                    <td
                      style={{
                        padding: '14px 12px',
                        borderBottom: '1px solid #eef1f6',
                      }}
                    >
                      {patient.department}
                    </td>

                    <td
                      style={{
                        padding: '14px 12px',
                        borderBottom: '1px solid #eef1f6',
                      }}
                    >
                      <span className="module-status">
                        {patient.status}
                      </span>
                    </td>

                    <td
                      style={{
                        padding: '14px 12px',
                        borderBottom: '1px solid #eef1f6',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      <button
                        type="button"
                        onClick={() => startEditing(patient)}
                        style={{
                          ...buttonStyle,
                          background: '#eef2ff',
                          color: '#3157c8',
                          marginRight: '8px',
                        }}
                      >
                        Edit
                      </button>

                      <button
                        type="button"
                        disabled={deletingId === patient.id}
                        onClick={() => void handleDelete(patient)}
                        style={{
                          ...buttonStyle,
                          background: '#fff0f0',
                          color: '#b42318',
                          opacity:
                            deletingId === patient.id ? 0.6 : 1,
                        }}
                      >
                        {deletingId === patient.id
                          ? 'Deleting...'
                          : 'Delete'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <p
          style={{
            color: '#667085',
            fontSize: '12px',
            marginTop: '16px',
          }}
        >
          Development environment. Use synthetic demonstration data only.
        </p>
      </section>
    </div>
  )
}

export default PatientsPage
