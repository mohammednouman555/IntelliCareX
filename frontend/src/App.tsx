import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react'

import './App.css'

import { authApi } from './services/authApi'

import { getAccessToken } from './services/auth'

import type { User } from './types/auth'

const PatientsPage = lazy(() => import('./features/patients/PatientsPage'))
const AnalyticsPage = lazy(() => import('./features/analytics/AnalyticsPage'))
const DemandForecastingPage = lazy(() => import('./features/forecasting/DemandForecastingPage'))
const WorkforceOptimizationPage = lazy(() => import('./features/WorkforceOptimizationPage'))
const ExplainableAIPage = lazy(() => import('./features/ExplainableAIPage'))
const DigitalTwinPage = lazy(() => import('./features/DigitalTwinPage'))
const ScenarioComparisonPage = lazy(() => import('./features/ScenarioComparisonPage'))
const SimulationControlCenter = lazy(() => import('./features/simulation/SimulationControlCenter'))
const NetworkSurgeResiliencePage = lazy(() => import('./features/NetworkSurgeResiliencePage'))
const DecisionSupportPage = lazy(() => import('./features/DecisionSupportPage'))
const CyberResiliencePage = lazy(() => import('./features/CyberResiliencePage'))
const ResourceManagement = lazy(() => import('./components/ResourceManagement'))
const ResourceAnalytics = lazy(() => import('./components/ResourceAnalytics'))
const DepartmentsPage = lazy(() => import('./features/departments/DepartmentsPage'))



import {

  appointmentApi,

  bedApi,

  dashboardApi,

  departmentApi,

  patientApi,

  staffApi,
  dataRefreshApi,
} from './services/api'

import type {

  Appointment,

  Bed,

  BedInput,

  DashboardSummary,

  Department,

  Patient,

  Staff,

} from './types/hospital'



const workspacePages = [

  { label: 'Overview', icon: '▦' },

  { label: 'Patients', icon: '♙' },

  { label: 'Departments', icon: '▦' },

  { label: 'Appointments', icon: '▣' },

  { label: 'Resources', icon: '▤' },

  { label: 'Staff & Workforce', icon: '♧' },

]



const intelligencePages = [

  { label: 'Decision Support', icon: '◆' },

  { label: 'Analytics', icon: '⌁' },

  { label: 'Demand Forecasting', icon: '◷' },

  { label: 'Workforce Optimization', icon: '◈' },

  { label: 'Explainable AI', icon: '✦' },

  { label: 'Digital Twin', icon: '◇' },

  { label: 'Scenario Comparison', icon: '⇄' },
  { label: 'Simulation Control Center', icon: '◉' },
  { label: 'Network Surge Resilience', icon: '⌁' },
  { label: 'Cyber-Resilience', icon: '🛡' },

]



const initialAppointmentForm = {

  patient_id: '',

  doctor_id: '',

  department_id: '',

  appointment_time: '',

  appointment_type: 'Consultation',

  status: 'Scheduled',

  notes: '',

}

type DashboardDateRange = {
  startDate: string
  endDate: string
}

function localDateInputValue(date = new Date()): string {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function localDateInputValueRange(): DashboardDateRange {
  const today = localDateInputValue()
  return { startDate: today, endDate: today }
}

function localDateRangeBounds(range: DashboardDateRange) {
  const start = new Date(`${range.startDate}T00:00:00`)
  const end = new Date(`${range.endDate}T00:00:00`)
  end.setDate(end.getDate() + 1)

  return {
    startAt: start.toISOString(),
    endAt: end.toISOString(),
  }
}

function formatLocalDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}


function App() {
  const [minimumAppointmentDateTime] = useState(
    () => new Date(Date.now() + 60000).toISOString().slice(0, 16),
  )

  const [activePage, setActivePage] = useState('Overview')

  const [user, setUser] = useState<User | null>(null)

  const [authLoading, setAuthLoading] = useState(true)

  const [loginUsername, setLoginUsername] = useState('')

  const [loginPassword, setLoginPassword] = useState('')

  const [loginError, setLoginError] = useState('')

  const [loginLoading, setLoginLoading] = useState(false)
  const [dataRefreshing, setDataRefreshing] = useState(false)
  const [dataRefreshMessage, setDataRefreshMessage] = useState('')
  const [dataRefreshError, setDataRefreshError] = useState('')
  const refreshInProgress = useRef(false)
  const [dateRange, setDateRange] =
    useState<DashboardDateRange>(localDateInputValueRange)
  const [dateRangeDraft, setDateRangeDraft] = useState(dateRange)
  const [dateRangeError, setDateRangeError] = useState('')



  const [dashboard, setDashboard] =

    useState<DashboardSummary | null>(null)

  const [appointments, setAppointments] =

    useState<Appointment[]>([])

  const [beds, setBeds] = useState<Bed[]>([])
  const [bedSearch, setBedSearch] = useState('')
  const [bedFormOpen, setBedFormOpen] = useState(false)
  const [editingBedId, setEditingBedId] = useState<string | null>(null)
  const [bedSaving, setBedSaving] = useState(false)
  const [bedMessage, setBedMessage] = useState('')
  const [bedDraft, setBedDraft] = useState<BedInput>({ bed_code: '', ward: '', bed_type: 'General', status: 'Available', department_id: '' })

  const [staff, setStaff] = useState<Staff[]>([])

  const [patients, setPatients] = useState<Patient[]>([])

  const [departments, setDepartments] = useState<Department[]>([])



  const [dashboardLoading, setDashboardLoading] = useState(false)

  const [appointmentsLoading, setAppointmentsLoading] = useState(false)

  const [bedsLoading, setBedsLoading] = useState(false)

  const [staffLoading, setStaffLoading] = useState(false)



  const [dashboardError, setDashboardError] = useState('')

  const [appointmentsError, setAppointmentsError] = useState('')

  const [bedsError, setBedsError] = useState('')

  const [staffError, setStaffError] = useState('')



  const [showAppointmentForm, setShowAppointmentForm] = useState(false)

  const [appointmentSaving, setAppointmentSaving] = useState(false)

  const [editingAppointmentId, setEditingAppointmentId] =

    useState<string | null>(null)

  const [updatingAppointmentId, setUpdatingAppointmentId] =

    useState<string | null>(null)

  const [appointmentToDelete, setAppointmentToDelete] =

    useState<Appointment | null>(null)

  const [deletingAppointmentId, setDeletingAppointmentId] =

    useState<string | null>(null)

  const [appointmentFormMessage, setAppointmentFormMessage] = useState('')

  const [appointmentFormError, setAppointmentFormError] = useState('')

  const [appointmentForm, setAppointmentForm] = useState(

    initialAppointmentForm,

  )




  useEffect(() => {

    let cancelled = false



    async function restoreSession() {

      if (!getAccessToken()) {

        setAuthLoading(false)

        return

      }



      try {

        const currentUser = await authApi.me()

        if (!cancelled) setUser(currentUser)

      } catch {

        if (!cancelled) setUser(null)

      } finally {

        if (!cancelled) setAuthLoading(false)

      }

    }



    void restoreSession()



    return () => {

      cancelled = true

    }

  }, [])



  async function handleLogin(event: FormEvent<HTMLFormElement>) {

    event.preventDefault()

    setLoginError('')

    setLoginLoading(true)



    try {

      await authApi.login(loginUsername.trim(), loginPassword)

      const currentUser = await authApi.me()

      setUser(currentUser)

      setLoginPassword('')

    } catch (error) {

      setUser(null)

      setLoginError(

        error instanceof Error ? error.message : 'Login failed.',

      )

    } finally {

      setLoginLoading(false)

    }

  }



  async function handleDataRefresh() {
    if (refreshInProgress.current) return

    refreshInProgress.current = true
    setDataRefreshing(true)
    setDataRefreshMessage('')
    setDataRefreshError('')
    let refreshCompleted = false
    let dashboardReloadStarted = false

    try {
      const result = await dataRefreshApi.refresh()
      refreshCompleted = true

      if (activePage === 'Overview') {
        dashboardReloadStarted = true
        setDashboardLoading(true)
        const bounds = localDateRangeBounds(dateRange)
        const summary = await dashboardApi.summary(
          bounds.startAt,
          bounds.endAt,
        )
        setDashboard(summary)
        setDashboardError('')
      }

      setDataRefreshMessage(result.message)
    } catch (error) {
      const message =
        error instanceof Error ? error.message : 'Data refresh failed.'
      setDataRefreshError(
        refreshCompleted
          ? `Data refresh completed, but the dashboard could not be reloaded: ${message}`
          : message,
      )
      if (activePage === 'Overview') setDashboardError(message)
    } finally {
      if (dashboardReloadStarted) setDashboardLoading(false)
      refreshInProgress.current = false
      setDataRefreshing(false)
    }
  }

  function applyDateRange() {
    if (!dateRangeDraft.startDate || !dateRangeDraft.endDate) {
      setDateRangeError('Select both a start date and an end date.')
      return
    }

    if (dateRangeDraft.startDate > dateRangeDraft.endDate) {
      setDateRangeError('The start date must be on or before the end date.')
      return
    }

    setDateRangeError('')
    setDateRange(dateRangeDraft)
  }

  function applyTodayDateRange() {
    const today = localDateInputValue()
    const range = { startDate: today, endDate: today }
    setDateRangeDraft(range)
    setDateRange(range)
    setDateRangeError('')
  }

  function handleLogout() {

    authApi.logout()

    setUser(null)

    setLoginPassword('')

    setLoginError('')

    setActivePage('Overview')

    setShowAppointmentForm(false)

  }



  useEffect(() => {

    if (!user || activePage !== 'Overview') return



    let cancelled = false



    async function loadOverview() {

      setDashboardLoading(true)

      setDashboardError('')
      setDashboard(null)



      try {

        const bounds = localDateRangeBounds(dateRange)
        const summary = await dashboardApi.summary(
          bounds.startAt,
          bounds.endAt,
        )

        if (!cancelled) setDashboard(summary)

      } catch (error) {

        if (!cancelled) {

          setDashboardError(

            error instanceof Error

              ? error.message

              : 'Failed to load dashboard.',

          )

        }

      } finally {

        if (!cancelled) setDashboardLoading(false)

      }

    }



    void loadOverview()



    return () => {

      cancelled = true

    }

  }, [activePage, user, dateRange])



  useEffect(() => {

    if (!user || activePage !== 'Appointments') return



    let cancelled = false



    async function loadAppointmentsPage() {

      setAppointmentsLoading(true)

      setAppointmentsError('')



      try {

        const [appointmentData, patientData, departmentData, staffData] =

          await Promise.all([

            appointmentApi.list(),

            patientApi.list(),

            departmentApi.list(),

            staffApi.list(),

          ])



        if (cancelled) return



        setAppointments(appointmentData)

        setPatients(patientData)

        setDepartments(departmentData)

        setStaff(staffData)

      } catch (error) {

        if (!cancelled) {

          setAppointmentsError(

            error instanceof Error

              ? error.message

              : 'Failed to load appointment data.',

          )

        }

      } finally {

        if (!cancelled) setAppointmentsLoading(false)

      }

    }



    void loadAppointmentsPage()



    return () => {

      cancelled = true

    }

  }, [activePage, user])



  useEffect(() => {

    if (!user || activePage !== 'Bed Management') return



    let cancelled = false



    async function loadBeds() {

      setBedsLoading(true)

      setBedsError('')



      try {
        const [bedData, departmentData] = await Promise.all([
          bedApi.list(),
          departmentApi.list(),
        ])

        if (!cancelled) {
          setBeds(bedData)
          setDepartments(departmentData)
        }

      } catch (error) {

        if (!cancelled) {

          setBedsError(

            error instanceof Error ? error.message : 'Failed to load beds.',

          )

        }

      } finally {

        if (!cancelled) setBedsLoading(false)

      }

    }



    void loadBeds()



    return () => {

      cancelled = true

    }

  }, [activePage, user])



  useEffect(() => {

    if (!user || activePage !== 'Staff & Workforce') return



    let cancelled = false



    async function loadStaff() {

      setStaffLoading(true)

      setStaffError('')



      try {

        const data = await staffApi.list()

        if (!cancelled) setStaff(data)

      } catch (error) {

        if (!cancelled) {

          setStaffError(

            error instanceof Error ? error.message : 'Failed to load staff.',

          )

        }

      } finally {

        if (!cancelled) setStaffLoading(false)

      }

    }



    void loadStaff()



    return () => {

      cancelled = true

    }

  }, [activePage, user])



  async function refreshBeds() {
    setBedsLoading(true)
    setBedsError('')
    try {
      const [bedData, departmentData] = await Promise.all([bedApi.list(), departmentApi.list()])
      setBeds(bedData)
      setDepartments(departmentData)
    } catch (error) {
      setBedsError(error instanceof Error ? error.message : 'Failed to load beds and departments.')
    } finally { setBedsLoading(false) }
  }

  function startAddBed() {
    setEditingBedId(null)
    setBedDraft({ bed_code: '', ward: '', bed_type: 'General', status: 'Available', department_id: departments[0]?.id ?? '' })
    setBedMessage('')
    setBedsError('')
    setBedFormOpen(true)
  }

  function startEditBed(bed: Bed) {
    setEditingBedId(bed.id)
    setBedDraft({ bed_code: bed.bed_code, ward: bed.ward, bed_type: bed.bed_type, status: bed.status, department_id: bed.department_id })
    setBedMessage('')
    setBedsError('')
    setBedFormOpen(true)
  }

  async function saveBed(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBedSaving(true)
    setBedsError('')
    setBedMessage('')
    try {
      if (editingBedId) await bedApi.update(editingBedId, bedDraft)
      else await bedApi.create(bedDraft)
      setBedMessage(editingBedId ? 'Bed updated successfully.' : 'Bed added successfully.')
      setBedFormOpen(false)
      setEditingBedId(null)
      await refreshBeds()
    } catch (error) { setBedsError(error instanceof Error ? error.message : 'Unable to save bed.') }
    finally { setBedSaving(false) }
  }

  async function deleteBed(bed: Bed) {
    if (!window.confirm(`Delete bed ${bed.bed_code}? This cannot be undone.`)) return
    setBedsError('')
    setBedMessage('')
    try { await bedApi.delete(bed.id); setBeds((current) => current.filter((item) => item.id !== bed.id)); setBedMessage(`Bed ${bed.bed_code} deleted.`) }
    catch (error) { setBedsError(error instanceof Error ? error.message : 'Unable to delete bed.') }
  }

  const doctors = staff.filter(

    (member) =>

      member.role.toLowerCase() === 'doctor' &&

      member.status.toLowerCase() === 'active',

  )



  const departmentDoctors = doctors.filter(

    (doctor) =>

      !appointmentForm.department_id ||

      doctor.department_id === appointmentForm.department_id,

  )



  function handleAppointmentDepartmentChange(departmentId: string) {

    setAppointmentForm((previous) => ({

      ...previous,

      department_id: departmentId,

      doctor_id: '',

    }))

    setAppointmentFormError('')

    setAppointmentFormMessage('')

  }



  function handleEditAppointment(appointment: Appointment) {

    const appointmentDate = new Date(appointment.appointment_time)

    const localDateTime = new Date(

      appointmentDate.getTime() -

        appointmentDate.getTimezoneOffset() * 60_000,

    )

      .toISOString()

      .slice(0, 16)



    setEditingAppointmentId(appointment.id)

    setAppointmentForm({

      patient_id: appointment.patient_id,

      doctor_id: appointment.doctor_id,

      department_id: appointment.department_id,

      appointment_time: localDateTime,

      appointment_type: appointment.appointment_type,

      status: appointment.status,

      notes: appointment.notes ?? '',

    })

    setAppointmentFormError('')

    setAppointmentFormMessage('')

    setShowAppointmentForm(true)

  }



  async function handleAppointmentUpdate(

    event: FormEvent<HTMLFormElement>,

  ) {

    event.preventDefault()

    if (!editingAppointmentId) return



    setAppointmentFormError('')

    setAppointmentFormMessage('')



    if (

      !appointmentForm.patient_id ||

      !appointmentForm.doctor_id ||

      !appointmentForm.department_id ||

      !appointmentForm.appointment_time ||

      !appointmentForm.appointment_type ||

      !appointmentForm.status

    ) {

      setAppointmentFormError('Please complete all required fields.')

      return

    }



    const appointmentDate = new Date(appointmentForm.appointment_time)



    if (Number.isNaN(appointmentDate.getTime())) {

      setAppointmentFormError('Please select a valid appointment date and time.')

      return

    }



    if (appointmentDate.getTime() <= Date.now()) {

      setAppointmentFormError('Please select a future date and time.')

      return

    }



    setAppointmentSaving(true)



    try {

      await appointmentApi.update(editingAppointmentId, {

        patient_id: appointmentForm.patient_id,

        doctor_id: appointmentForm.doctor_id,

        department_id: appointmentForm.department_id,

        appointment_time: appointmentDate.toISOString(),

        appointment_type: appointmentForm.appointment_type,

        status: appointmentForm.status,

        notes: appointmentForm.notes.trim() || null,

      })



      const refreshedAppointments = await appointmentApi.list()

      setAppointments(refreshedAppointments)

      setAppointmentFormMessage('Appointment updated successfully.')

      setShowAppointmentForm(false)

      setEditingAppointmentId(null)

      setAppointmentForm(initialAppointmentForm)

    } catch (error) {

      setAppointmentFormError(

        error instanceof Error

          ? error.message

          : 'Failed to update the appointment.',

      )

    } finally {

      setAppointmentSaving(false)

    }

  }



  async function handleAppointmentStatusChange(

    appointment: Appointment,

    status: string,

  ) {

    if (status === appointment.status) return



    setUpdatingAppointmentId(appointment.id)

    setAppointmentsError('')

    setAppointmentFormMessage('')



    try {

      await appointmentApi.update(appointment.id, { status })

      const refreshedAppointments = await appointmentApi.list()

      setAppointments(refreshedAppointments)

      setAppointmentFormMessage(`Appointment status changed to ${status}.`)

    } catch (error) {

      setAppointmentsError(

        error instanceof Error

          ? error.message

          : 'Failed to change appointment status.',

      )

    } finally {

      setUpdatingAppointmentId(null)

    }

  }



  async function handleDeleteAppointment() {

    if (!appointmentToDelete || deletingAppointmentId) return



    const appointment = appointmentToDelete

    setDeletingAppointmentId(appointment.id)

    setAppointmentsError('')



    try {

      await appointmentApi.delete(appointment.id)

      setAppointments((current) =>

        current.filter((item) => item.id !== appointment.id),

      )

      setAppointmentToDelete(null)

      setAppointmentsError('')

      setAppointmentFormMessage(

        'Appointment deleted successfully. The patient record was not deleted.',

      )

    } catch (error) {

      setAppointmentsError(

        error instanceof Error

          ? error.message

          : 'Failed to delete the appointment.',

      )

    } finally {

      setDeletingAppointmentId(null)

    }

  }



  async function handleAppointmentSubmit(

    event: FormEvent<HTMLFormElement>,

  ) {

    event.preventDefault()

    setAppointmentFormError('')

    setAppointmentFormMessage('')



    if (

      !appointmentForm.patient_id ||

      !appointmentForm.doctor_id ||

      !appointmentForm.department_id ||

      !appointmentForm.appointment_time ||

      !appointmentForm.appointment_type

    ) {

      setAppointmentFormError('Please complete all required fields.')

      return

    }



    const appointmentDate = new Date(appointmentForm.appointment_time)



    if (Number.isNaN(appointmentDate.getTime())) {

      setAppointmentFormError('Please select a valid appointment date and time.')

      return

    }



    if (appointmentDate.getTime() <= Date.now()) {

      setAppointmentFormError('Please select a future date and time.')

      return

    }



    setAppointmentSaving(true)



    try {

      await appointmentApi.create({

        patient_id: appointmentForm.patient_id,

        doctor_id: appointmentForm.doctor_id,

        department_id: appointmentForm.department_id,

        appointment_time: appointmentDate.toISOString(),

        appointment_type: appointmentForm.appointment_type,

        status: appointmentForm.status,

        notes: appointmentForm.notes.trim() || null,

      })



      const refreshedAppointments = await appointmentApi.list()

      setAppointments(refreshedAppointments)

      setAppointmentFormMessage('Appointment scheduled successfully.')

      setAppointmentForm(initialAppointmentForm)

      setShowAppointmentForm(false)

    } catch (error) {

      setAppointmentFormError(

        error instanceof Error

          ? error.message

          : 'Failed to schedule the appointment.',

      )

    } finally {

      setAppointmentSaving(false)

    }

  }



  function renderNavigationItem(label: string, icon: string) {

    return (

      <a

        key={label}

        className={`nav-link ${activePage === label ? 'active' : ''}`}

        href={`#${label.toLowerCase().replaceAll(' ', '-')}`}

        onClick={(event) => {

          event.preventDefault()

          setActivePage(label)

        }}

      >

        <span>{icon}</span> {label}

      </a>

    )

  }



  function formatDateTime(value: string) {

    return new Date(value).toLocaleString()

  }



  function getStatusClass(status: string) {

    const normalized = status.toLowerCase()



    if (

      normalized === 'active' ||

      normalized === 'available' ||

      normalized === 'scheduled' ||

      normalized === 'confirmed'

    ) {

      return 'status-active'

    }



    if (

      normalized === 'occupied' ||

      normalized === 'admitted'

    ) {

      return 'status-warning'

    }



    if (

      normalized === 'discharged' ||

      normalized === 'inactive' ||

      normalized === 'cancelled'

    ) {

      return 'status-inactive'

    }



    return ''

  }



  function patientName(patientId: string) {

    const patient = patients.find((item) => item.id === patientId)

    return patient

      ? `${patient.full_name} (${patient.patient_code})`

      : `Patient record unavailable`

  }



  function doctorName(doctorId: string) {

    const doctor = staff.find((item) => item.id === doctorId)

    return doctor ? doctor.full_name : 'Doctor record unavailable'

  }



  function departmentName(departmentId: string) {

    const department = departments.find((item) => item.id === departmentId)

    return department ? department.name : 'Department record unavailable'

  }



  if (authLoading) {

    return (

      <div className="auth-loading" role="status">

        Checking your session...

      </div>

    )

  }



  if (!user) {

    return (

      <main className="login-page">

        <form className="login-card" onSubmit={handleLogin}>

          <div className="login-brand">

            <div className="login-brand-icon">✚</div>

            <div>

              <h2>

                IntelliCare<span>X</span>

              </h2>

              <p>HOSPITAL INTELLIGENCE</p>

            </div>

          </div>



          <h1>Sign in</h1>

          <p className="login-description">

            Access your hospital workspace securely.

          </p>



          <div className="login-field">

            <label htmlFor="login-username">Username</label>

            <input

              id="login-username"

              type="text"

              autoComplete="username"

              value={loginUsername}

              onChange={(event) => setLoginUsername(event.target.value)}

              placeholder="Enter your username"

              required

            />

          </div>



          <div className="login-field">

            <label htmlFor="login-password">Password</label>

            <input

              id="login-password"

              type="password"

              autoComplete="current-password"

              value={loginPassword}

              onChange={(event) => setLoginPassword(event.target.value)}

              placeholder="Enter your password"

              required

            />

          </div>



          {loginError && (

            <div className="login-error" role="alert">

              {loginError}

            </div>

          )}



          <button

            className="login-submit"

            type="submit"

            disabled={loginLoading}

          >

            {loginLoading ? 'Signing in...' : 'Sign in'}

          </button>



          <div className="login-footer">

            IntelliCareX · Intelligent Hospital Management

          </div>

        </form>

      </main>

    )

  }

    return (

    <div className="app-shell">

      <aside className="sidebar">

        <div className="brand">

          <div className="brand-icon">✚</div>

          <div>

            <h2>

              IntelliCare<span>X</span>

            </h2>

            <p>HOSPITAL INTELLIGENCE</p>

          </div>

        </div>



        <div className="nav-heading">WORKSPACE</div>

        <nav className="navigation">

          {workspacePages.map((page) =>

            renderNavigationItem(page.label, page.icon),

          )}

        </nav>



        <div className="nav-heading intelligence-heading">INTELLIGENCE</div>

        <nav className="navigation">

          {intelligencePages
            .filter(
              (page) =>
                page.label !== 'Network Surge Resilience' ||
                user.role !== 'Receptionist',
            )
            .map((page) =>
              renderNavigationItem(page.label, page.icon),
            )}

        </nav>



        <div className="sidebar-bottom">

          <div className="system-status">

            <span className="status-dot" />

            System operational

          </div>



          <div className="profile">

            <div className="avatar">

              {(user.full_name || user.username).slice(0, 2).toUpperCase()}

            </div>

            <div>

              <strong>{user.full_name || user.username}</strong>

              <p>{user.role}</p>

            </div>

            <button

              type="button"

              className="profile-menu"

              onClick={handleLogout}

              aria-label="Sign out"

              title="Sign out"

            >

              Logout

            </button>

          </div>

        </div>

      </aside>



      <main className="main-content" id="overview">

        <header className="topbar">

          <div className="breadcrumb">

            Workspace <span>/</span> <strong>{activePage}</strong>

          </div>

          <div className="topbar-actions">

            <button
              className="data-refresh-button"
              type="button"
              onClick={() => void handleDataRefresh()}
              disabled={dataRefreshing || dashboardLoading || user.role !== 'Admin'}
              title="Admin-only: refresh synthetic development records"
            >
              {dataRefreshing ? 'Refreshing…' : '↻ Refresh Data'}
            </button>

            <button className="icon-button" aria-label="Notifications">

              ♧<i />

            </button>

            <div className="top-avatar">

              {(user.full_name || user.username).slice(0, 2).toUpperCase()}

            </div>

          </div>

        </header>
        {dataRefreshMessage && <div className="data-refresh-feedback success" role="status">{dataRefreshMessage}</div>}
        {dataRefreshError && <div className="data-refresh-feedback error" role="alert">{dataRefreshError}</div>}

        <Suspense fallback={<div className="page" role="status">Loading workspace...</div>}>
        {activePage === 'Overview' ? (

          <section className="dashboard">

            <div className="welcome-row">

              <div>

                <p className="eyebrow">HOSPITAL OPERATIONS</p>

                <h1>

                  Good morning, {user.full_name || user.username} <span>✦</span>

                </h1>

                <p className="subtitle">
                  Patient registrations and appointments for the selected
                  range; bed and staff figures are current snapshots.
                </p>

              </div>

                <div className="date-range-controls">
                  <label>
                    From
                    <input
                      type="date"
                      value={dateRangeDraft.startDate}
                      onChange={(event) =>
                        setDateRangeDraft((current) => ({
                          ...current,
                          startDate: event.target.value,
                        }))
                      }
                      aria-label="Start date"
                    />
                  </label>
                  <label>
                    To
                    <input
                      type="date"
                      value={dateRangeDraft.endDate}
                      onChange={(event) =>
                        setDateRangeDraft((current) => ({
                          ...current,
                          endDate: event.target.value,
                        }))
                      }
                      aria-label="End date"
                    />
                  </label>
                  <button
                    className="date-range-apply"
                    type="button"
                    onClick={applyDateRange}
                    disabled={dashboardLoading}
                  >
                    Apply range
                  </button>
                  <button
                    className="date-range-today"
                    type="button"
                    onClick={applyTodayDateRange}
                    disabled={dashboardLoading}
                  >
                    Today
                  </button>
                  <span className="date-range-current" aria-live="polite">
                    Showing {formatLocalDate(dateRange.startDate)}
                    {dateRange.startDate !== dateRange.endDate &&
                      ` – ${formatLocalDate(dateRange.endDate)}`}
                  </span>
                  {dateRangeError && (
                    <span className="date-range-error" role="alert">
                      {dateRangeError}
                    </span>
                  )}
                </div>

            </div>



            <div className="section-title">

              <h2>Operational Overview</h2>

              <span>
                Database-backed snapshot · synthetic development records
              </span>

            </div>



            {dashboardError && (

              <div className="panel">

                <p>{dashboardError}</p>

              </div>

            )}



            <div className="metrics-grid">

              <article className="metric-card">

                <div className="metric-top">

                  <span className="metric-label">Patient Registrations</span>

                  <span className="metric-icon">♙</span>

                </div>

                <div className="metric-value">

                  {dashboardLoading
                    ? '...'
                    : dashboardError && !dashboard
                      ? '—'
                      : dashboard?.total_patients ?? 0}

                </div>

                <div className="metric-foot">

                  <span className="metric-change">
                    Patient registrations in selected range
                  </span>

                </div>

              </article>



              <article className="metric-card">

                <div className="metric-top">

                  <span className="metric-label">Available Registered Beds</span>

                  <span className="metric-icon">▤</span>

                </div>

                <div className="metric-value">

                  {dashboardLoading
                    ? '...'
                    : dashboardError && !dashboard
                      ? '—'
                      : dashboard?.available_beds ?? 0}

                </div>

                <div className="metric-foot">

                  <span className="metric-change">

                    {dashboard?.occupied_beds ?? 0} occupied of {dashboard?.total_beds ?? 0} registered

                  </span>

                </div>

              </article>



              <article className="metric-card">

                <div className="metric-top">

                  <span className="metric-label">Scheduled Appointments</span>

                  <span className="metric-icon">▦</span>

                </div>

                <div className="metric-value">

                  {dashboardLoading
                    ? '...'
                    : dashboardError && !dashboard
                      ? '—'
                      : dashboard?.scheduled_appointments ?? 0}

                </div>

                <div className="metric-foot">

                  <span className="metric-change">

                    Status: Scheduled · appointment time in selected range

                  </span>

                </div>

              </article>



              <article className="metric-card">

                <div className="metric-top">

                  <span className="metric-label">Staff</span>

                  <span className="metric-icon">♧</span>

                </div>

                <div className="metric-value">

                  {dashboardLoading
                    ? '...'
                    : dashboardError && !dashboard
                      ? '—'
                      : dashboard?.total_staff ?? 0}

                </div>

                <div className="metric-foot">

                  <span className="metric-change">Current staff records</span>

                </div>

              </article>

            </div>



            <div className="content-grid">

              <section className="panel department-panel">

                <div className="panel-heading">

                  <div>

                    <h2>Department Activity</h2>

                    <p>Registered bed status and utilization of configured capacity</p>
                  </div>
                </div>



                {dashboardLoading ? (

                  <p>Loading department activity...</p>

                ) : dashboardError && !dashboard ? (
                  <p>Department activity is unavailable.</p>
                ) : !dashboard?.department_activity ||
                  dashboard.department_activity.length === 0 ? (

                  <p>No department activity found.</p>

                ) : (

                  <div className="department-list">

                    {dashboard.department_activity.map((department) => (

                      <div

                        className="department-row"

                        key={department.department_id}

                      >

                        <div className="department-info">

                          <strong>{department.department_name}</strong>
                          <span>
                            {department.occupied_beds} occupied /{' '}
                            {department.total_beds} registered beds
                            <span className="muted">
                              {' • '}
                              Configured capacity {department.capacity}
                              {' • '}
                              {department.available_beds} available

                            </span>

                          </span>

                        </div>

                        <div className="progress-track">

                          <div

                            className="progress-fill"

                            style={{

                              width: `${Math.min(

                                department.utilization_percentage,

                                100,

                              )}%`,

                            }}

                          />

                        </div>

                        <span className="percentage">
                          {department.capacity > 0
                            ? `${department.utilization_percentage}% of configured capacity`
                            : 'N/A — no configured capacity'}
                        </span>

                      </div>

                    ))}

                  </div>

                )}



                <div className="panel-note">

                  <span className="status-dot" />

                  Availability uses beds marked Available; utilization uses configured capacity

                </div>

              </section>



              <section className="panel insights-panel">

                <div className="panel-heading">

                  <div>

                    <h2>Intelligence Center</h2>

                    <p>Decision-support modules</p>

                  </div>

                  <span className="ai-mark">✦ AI</span>

                </div>



                <button
                  className="insight-card"
                  type="button"
                  onClick={() => setActivePage('Demand Forecasting')}
                >
                  <div className="insight-icon purple">⌁</div>
                  <div>
                    <strong>Demand Forecasting</strong>
                    <p>Predict future patient demand</p>
                  </div>
                  <span className="module-status">Implemented</span>
                </button>

                <button
                  className="insight-card"
                  type="button"
                  onClick={() => setActivePage('Workforce Optimization')}
                >
                  <div className="insight-icon blue">◇</div>
                  <div>
                    <strong>Workforce Optimization</strong>
                    <p>Explore staffing allocation and demand</p>
                  </div>
                  <span className="module-status">Implemented</span>
                </button>

                <button
                  className="insight-card"
                  type="button"
                  onClick={() => setActivePage('Digital Twin')}
                >
                  <div className="insight-icon green">◎</div>
                  <div>
                    <strong>Digital Twin</strong>
                    <p>Model hospital workflows</p>
                  </div>
                  <span className="module-status">Implemented</span>
                </button>

              </section>

            </div>



            <footer className="dashboard-footer">

              <span>

                IntelliCareX <span className="footer-separator">•</span>{' '}

                Intelligent Hospital Management

              </span>

              <span>

                Prototype v0.2.0 <span className="footer-separator">•</span>{' '}

                Synthetic demo data

              </span>

            </footer>

          </section>

        ) : (

          <section className="dashboard">

            {![
              'Departments',
              'Patients',
              'Decision Support',
              'Analytics',
              'Demand Forecasting',
              'Workforce Optimization',
              'Explainable AI',
              'Digital Twin',
              'Scenario Comparison',
              'Cyber-Resilience',
              'Medical Equipment',
              'Supplies & Inventory',
              'Pharmacy Stock',
              'Resource Analytics',
            ].includes(activePage) && (
              <div className="welcome-row">
                <div>
                  <p className="eyebrow">INTELLICAREX MODULE</p>
                  <h1>{activePage}</h1>
                  <p className="subtitle">
                    {activePage === 'Appointments'
                      ? 'Schedule and manage patient appointments.'
                      : activePage === 'Resources'
                        ? 'Manage hospital resources from one workspace.'
                        : activePage === 'Bed Management'
                          ? 'Monitor hospital bed availability and occupancy.'
                          : activePage === 'Staff & Workforce'
                            ? 'Manage hospital staff and workforce records.'
                            : 'Hospital operations and decision support.'}
                  </p>
                </div>

                <button
                  className="date-button"
                  type="button"
                  onClick={() => setActivePage('Overview')}
                >
                  Back to Overview
                </button>
              </div>
            )}


            {activePage === 'Resources' ? (

              <section className="panel">

                <div className="panel-heading">

                  <div>

                    <h2>Hospital Resources</h2>

                    <p>

                      Monitor and manage the resources required for hospital

                      operations.

                    </p>

                  </div>

                </div>



                <div

                  style={{

                    display: 'grid',

                    gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))',

                    gap: '16px',

                    marginTop: '20px',

                  }}

                >

                  <button

                    type="button"

                    className="panel"

                    onClick={() => setActivePage('Bed Management')}

                    style={{

                      textAlign: 'left',

                      cursor: 'pointer',

                      color: 'inherit',

                      font: 'inherit',

                    }}

                  >

                    <h3>🛏️ Beds &amp; Wards</h3>

                    <p>

                      View bed availability, occupancy and existing bed records.

                    </p>

                    <span>Open bed management →</span>

                  </button>



                  {([
                    { title: '🩺 Medical Equipment', page: 'Medical Equipment', detail: 'Track equipment inventory, condition and maintenance.' },
                    { title: '📦 Supplies & Inventory', page: 'Supplies & Inventory', detail: 'Manage consumables, stock levels and replenishment.' },
                    { title: '💊 Pharmacy Stock', page: 'Pharmacy Stock', detail: 'Track medicine quantities, batches and expiry dates.' },
                    { title: '📊 Resource Analytics', page: 'Resource Analytics', detail: 'Review resource totals, stock risks and bed availability.' },
                  ]).map((item) => (
                    <button key={item.page} type="button" className="panel" onClick={() => setActivePage(item.page)} style={{ textAlign: 'left', cursor: 'pointer', color: 'inherit', font: 'inherit' }}>
                      <h3>{item.title}</h3><p>{item.detail}</p><span>Open module →</span>
                    </button>
                  ))}

                </div>

              </section>

            ) : activePage === 'Medical Equipment' ? (
              <ResourceManagement
                kind="equipment"
                user={user}
                onBack={() => setActivePage('Resources')}
              />
            ) : activePage === 'Supplies & Inventory' ? (
              <ResourceManagement
                kind="supplies"
                user={user}
                onBack={() => setActivePage('Resources')}
              />
            ) : activePage === 'Pharmacy Stock' ? (
              <ResourceManagement
                kind="pharmacy"
                user={user}
                onBack={() => setActivePage('Resources')}
              />

            ) : activePage === 'Resource Analytics' ? (
              <ResourceAnalytics onBack={() => setActivePage('Resources')} beds={beds} departments={departments} />
            ) : activePage === 'Departments' ? (
              <DepartmentsPage />
            ) : activePage === 'Patients' ? (
              <PatientsPage />


            ) : activePage === 'Decision Support' ? (

              <DecisionSupportPage />

            ) : activePage === 'Analytics' ? (

              <AnalyticsPage />

            ) : activePage === 'Demand Forecasting' ? (

              <DemandForecastingPage />

            ) : activePage === 'Workforce Optimization' ? (

              <WorkforceOptimizationPage />

            ) : activePage === 'Explainable AI' ? (

              <ExplainableAIPage />

            ) : activePage === 'Digital Twin' ? (

              <DigitalTwinPage />

            ) : activePage === 'Scenario Comparison' ? (

              <ScenarioComparisonPage />

            ) : activePage === 'Simulation Control Center' ? (

              <SimulationControlCenter user={user} />

            ) : activePage === 'Network Surge Resilience' ? (

              <NetworkSurgeResiliencePage user={user} />

            ) : activePage === 'Cyber-Resilience' ? (

              <CyberResiliencePage />

            ) : activePage === 'Appointments' ? (

              <section className="panel">

                <div className="panel-heading">

                  <div>

                    <h2>Appointments</h2>

                    <p>

                      Schedule appointments and review existing bookings.

                    </p>

                  </div>

                  <button

                    type="button"

                    className="primary-button"

                    onClick={() => {

                      setAppointmentFormError('')

                      setAppointmentFormMessage('')

                      if (showAppointmentForm) {

                        setEditingAppointmentId(null)

                        setAppointmentForm(initialAppointmentForm)

                      }

                      setShowAppointmentForm((visible) => !visible)

                    }}

                  >

                    {showAppointmentForm

                      ? 'Close Form'

                      : '+ Schedule Appointment'}

                  </button>

                </div>



                {appointmentFormMessage && (

                  <p role="status">{appointmentFormMessage}</p>

                )}

                {appointmentsError && (

                  <p role="alert">{appointmentsError}</p>

                )}



                {showAppointmentForm && (

                  <form

                    onSubmit={

                      editingAppointmentId

                        ? handleAppointmentUpdate

                        : handleAppointmentSubmit

                    }

                    style={{

                      display: 'grid',

                      gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',

                      gap: '16px',

                      margin: '20px 0 28px',

                      padding: '20px',

                      border: '1px solid #dce2ec',

                      borderRadius: '12px',

                    }}

                  >

                    <div className="login-field">

                      <label htmlFor="appointment-patient">Patient *</label>

                      <select

                        id="appointment-patient"

                        value={appointmentForm.patient_id}

                        onChange={(event) =>

                          setAppointmentForm((previous) => ({

                            ...previous,

                            patient_id: event.target.value,

                          }))

                        }

                        required

                      >

                        <option value="">Select patient</option>

                        {patients.map((patient) => (

                          <option key={patient.id} value={patient.id}>

                            {patient.full_name} ({patient.patient_code})

                          </option>

                        ))}

                      </select>

                    </div>



                    <div className="login-field">

                      <label htmlFor="appointment-department">

                        Department *

                      </label>

                      <select

                        id="appointment-department"

                        value={appointmentForm.department_id}

                        onChange={(event) =>

                          handleAppointmentDepartmentChange(event.target.value)

                        }

                        required

                      >

                        <option value="">Select department</option>

                        {departments.map((department) => (

                          <option key={department.id} value={department.id}>

                            {department.name}

                          </option>

                        ))}

                      </select>

                    </div>



                    <div className="login-field">

                      <label htmlFor="appointment-doctor">Doctor *</label>

                      <select

                        id="appointment-doctor"

                        value={appointmentForm.doctor_id}

                        onChange={(event) =>

                          setAppointmentForm((previous) => ({

                            ...previous,

                            doctor_id: event.target.value,

                          }))

                        }

                        required

                        disabled={!appointmentForm.department_id}

                      >

                        <option value="">Select doctor</option>

                        {departmentDoctors.map((doctor) => (

                          <option key={doctor.id} value={doctor.id}>

                            {doctor.full_name}

                            {doctor.specialization

                              ? ` — ${doctor.specialization}`

                              : ''}

                          </option>

                        ))}

                      </select>

                      {appointmentForm.department_id &&

                        departmentDoctors.length === 0 && (

                          <small>

                            No active doctors are available in this department.

                          </small>

                        )}

                    </div>



                    <div className="login-field">

                      <label htmlFor="appointment-datetime">

                        Date and time *

                      </label>

                      <input

                        id="appointment-datetime"

                        type="datetime-local"

                        value={appointmentForm.appointment_time}

                        onChange={(event) =>

                          setAppointmentForm((previous) => ({

                            ...previous,

                            appointment_time: event.target.value,

                          }))

                        }

                        min={minimumAppointmentDateTime}

                        required

                      />

                    </div>



                    <div className="login-field">

                      <label htmlFor="appointment-type">Appointment type *</label>

                      <select

                        id="appointment-type"

                        value={appointmentForm.appointment_type}

                        onChange={(event) =>

                          setAppointmentForm((previous) => ({

                            ...previous,

                            appointment_type: event.target.value,

                          }))

                        }

                        required

                      >

                        <option value="Consultation">Consultation</option>

                        <option value="Follow-up">Follow-up</option>

                        <option value="Emergency">Emergency</option>

                        <option value="Routine Checkup">Routine Checkup</option>

                        <option value="Review">Review</option>

                      </select>

                    </div>



                    <div className="login-field">

                      <label htmlFor="appointment-status">Status *</label>

                      <select

                        id="appointment-status"

                        value={appointmentForm.status}

                        onChange={(event) =>

                          setAppointmentForm((previous) => ({

                            ...previous,

                            status: event.target.value,

                          }))

                        }

                        required

                      >

                        <option value="Scheduled">Scheduled</option>

                        <option value="Confirmed">Confirmed</option>

                        <option value="Completed">Completed</option>

                        <option value="Cancelled">Cancelled</option>

                        <option value="No-Show">No-Show</option>

                      </select>

                    </div>



                    <div

                      className="login-field"

                      style={{ gridColumn: '1 / -1' }}

                    >

                      <label htmlFor="appointment-notes">Notes</label>

                      <textarea

                        id="appointment-notes"

                        rows={3}

                        value={appointmentForm.notes}

                        onChange={(event) =>

                          setAppointmentForm((previous) => ({

                            ...previous,

                            notes: event.target.value,

                          }))

                        }

                        placeholder="Optional appointment notes"

                      />

                    </div>



                    {appointmentFormError && (

                      <p

                        role="alert"

                        style={{ gridColumn: '1 / -1', margin: 0 }}

                      >

                        {appointmentFormError}

                      </p>

                    )}



                    <div

                      style={{

                        gridColumn: '1 / -1',

                        display: 'flex',

                        gap: '10px',

                        flexWrap: 'wrap',

                      }}

                    >

                      <button

                        type="submit"

                        className="primary-button"

                        disabled={appointmentSaving}

                      >

                        {appointmentSaving

                          ? editingAppointmentId

                            ? 'Saving Changes...'

                            : 'Scheduling...'

                          : editingAppointmentId

                            ? 'Save Changes'

                            : 'Confirm Appointment'}

                      </button>

                      <button

                        type="button"

                        className="date-button"

                        disabled={appointmentSaving}

                        onClick={() => {

                          setShowAppointmentForm(false)

                          setEditingAppointmentId(null)

                          setAppointmentFormError('')

                          setAppointmentFormMessage('')

                          setAppointmentForm(initialAppointmentForm)

                        }}

                      >

                        Cancel

                      </button>

                    </div>

                  </form>

                )}

                                {appointmentsLoading ? (

                  <p>Loading appointments...</p>

                ) : appointments.length === 0 ? (

                  <p>No appointments found.</p>

                ) : (

                  <div style={{ overflowX: 'auto' }}>

                    <table

                      style={{

                        width: '100%',

                        borderCollapse: 'collapse',

                      }}

                    >

                      <thead>

                        <tr>

                          <th>Patient</th>

                          <th>Doctor</th>

                          <th>Department</th>

                          <th>Date &amp; Time</th>

                          <th>Type</th>

                          <th>Status</th>

                          <th>Actions</th>

                        </tr>

                      </thead>

                      <tbody>

                        {appointments.map((appointment) => (

                          <tr key={appointment.id}>

                            <td>{patientName(appointment.patient_id)}</td>

                            <td>{doctorName(appointment.doctor_id)}</td>

                            <td>{departmentName(appointment.department_id)}</td>

                            <td>{formatDateTime(appointment.appointment_time)}</td>

                            <td>{appointment.appointment_type}</td>

                            <td>

                              <span

                                className={getStatusClass(appointment.status)}

                              >

                                {appointment.status}

                              </span>

                            </td>

                            <td>

                              <div

                                style={{

                                  display: 'flex',

                                  gap: '8px',

                                  flexWrap: 'wrap',

                                }}

                              >

                                <button

                                  type="button"

                                  className="date-button"

                                  disabled={

                                    updatingAppointmentId !== null ||

                                    appointmentSaving

                                  }

                                  onClick={() =>

                                    handleEditAppointment(appointment)

                                  }

                                >

                                  Edit

                                </button>

                                <button

                                  type="button"

                                  className="appointment-delete-button"

                                  disabled={

                                    deletingAppointmentId !== null ||

                                    updatingAppointmentId !== null ||

                                    appointmentSaving

                                  }

                                  onClick={() => {

                                    setAppointmentsError('')

                                    setAppointmentToDelete(appointment)

                                  }}

                                  aria-label={`Delete appointment for ${patientName(

                                    appointment.patient_id,

                                  )}`}

                                >

                                  Delete

                                </button>

                                <select

                                  aria-label={`Change status for ${patientName(

                                    appointment.patient_id,

                                  )}`}

                                  value={appointment.status}

                                  disabled={

                                    updatingAppointmentId === appointment.id ||

                                    appointmentSaving

                                  }

                                  onChange={(event) =>

                                    void handleAppointmentStatusChange(

                                      appointment,

                                      event.target.value,

                                    )

                                  }

                                >

                                  <option value="Scheduled">Scheduled</option>

                                  <option value="Confirmed">Confirmed</option>

                                  <option value="Completed">Completed</option>

                                  <option value="Cancelled">Cancelled</option>

                                  <option value="No-Show">No-Show</option>

                                </select>

                                {updatingAppointmentId === appointment.id && (

                                  <span role="status">Updating...</span>

                                )}

                              </div>

                            </td>

                          </tr>

                        ))}

                      </tbody>

                    </table>

                  </div>

                )}

              </section>

            ) : activePage === 'Bed Management' ? (
              <section className="panel">
                <div className="panel-heading">
                  <div><h2>Bed &amp; Ward Management</h2><p>Create, edit, track and remove hospital bed records.</p></div>
                  <button className="primary-button" type="button" onClick={() => bedFormOpen ? setBedFormOpen(false) : startAddBed()}>{bedFormOpen ? 'Close Form' : '+ Add Bed'}</button>
                </div>
                {bedMessage && <p role="status" className="resource-message success">{bedMessage}</p>}
                {bedsError && <p role="alert" className="resource-message error">{bedsError}</p>}
                {bedFormOpen && <form className="resource-form" onSubmit={saveBed}>
                  <h3>{editingBedId ? 'Edit Bed' : 'Add Bed'}</h3>
                  <div className="resource-form-grid">
                    <label>Bed code *<input required maxLength={40} value={bedDraft.bed_code} onChange={(e) => setBedDraft((d) => ({...d, bed_code:e.target.value}))} placeholder="e.g. ICU-001" /></label>
                    <label>Ward *<input required maxLength={100} value={bedDraft.ward} onChange={(e) => setBedDraft((d) => ({...d, ward:e.target.value}))} placeholder="e.g. ICU Ward" /></label>
                    <label>Bed type *<select value={bedDraft.bed_type} onChange={(e) => setBedDraft((d) => ({...d, bed_type:e.target.value}))}><option>General</option><option>ICU</option><option>Emergency</option><option>Private</option><option>Maternity</option><option>Pediatric</option></select></label>
                    <label>Status *<select value={bedDraft.status} onChange={(e) => setBedDraft((d) => ({...d, status:e.target.value}))}><option>Available</option><option>Occupied</option><option>Reserved</option><option>Maintenance</option><option>Out of Service</option></select></label>
                    <label>Department *<select required value={bedDraft.department_id} onChange={(e) => setBedDraft((d) => ({...d, department_id:e.target.value}))}><option value="">Select department</option>{departments.map((dept) => <option key={dept.id} value={dept.id}>{dept.name}</option>)}</select></label>
                  </div>
                  {departments.length === 0 && <p className="resource-form-hint">No departments loaded. Check backend connectivity and refresh this page.</p>}
                  <div className="resource-form-actions"><button className="primary-button" type="submit" disabled={bedSaving || !bedDraft.department_id}>{bedSaving ? 'Saving…' : editingBedId ? 'Save Changes' : 'Add Bed'}</button><button className="date-button" type="button" onClick={() => {setBedFormOpen(false);setEditingBedId(null)}}>Cancel</button></div>
                </form>}
                <div className="resource-toolbar"><input aria-label="Search beds" placeholder="Search bed code, ward, type, status..." value={bedSearch} onChange={(e) => setBedSearch(e.target.value)} /></div>
                {bedsLoading ? <p>Loading beds...</p> : beds.filter((bed) => [bed.bed_code,bed.ward,bed.bed_type,bed.status,departmentName(bed.department_id)].some((v) => v.toLowerCase().includes(bedSearch.toLowerCase()))).length === 0 ? <p>No beds match your search. Add a bed to begin.</p> : <div style={{overflowX:'auto'}}><table className="resource-table"><thead><tr><th>Bed</th><th>Ward</th><th>Type</th><th>Department</th><th>Status</th><th>Actions</th></tr></thead><tbody>{beds.filter((bed) => [bed.bed_code,bed.ward,bed.bed_type,bed.status,departmentName(bed.department_id)].some((v) => v.toLowerCase().includes(bedSearch.toLowerCase()))).map((bed) => <tr key={bed.id}><td><strong>{bed.bed_code}</strong></td><td>{bed.ward}</td><td>{bed.bed_type}</td><td>{departmentName(bed.department_id)}</td><td><span className={`resource-status ${bed.status.toLowerCase().replaceAll(' ','-')}`}>{bed.status}</span></td><td><div className="resource-row-actions"><button className="resource-button small secondary" type="button" onClick={() => startEditBed(bed)}>Edit</button><button className="resource-button small danger" type="button" onClick={() => void deleteBed(bed)}>Delete</button></div></td></tr>)}</tbody></table></div>}
                <p className="resource-storage-note">Bed records are stored in the IntelliCareX backend database.</p>
              </section>
            ) : activePage === 'Staff & Workforce' ? (

              <section className="panel">

                <div className="panel-heading">

                  <div>

                    <h2>Staff &amp; Workforce</h2>

                    <p>Hospital staff records and workforce status</p>

                  </div>

                </div>



                {staffError && <p role="alert">{staffError}</p>}



                {staffLoading ? (

                  <p>Loading staff...</p>

                ) : staff.length === 0 ? (

                  <p>No staff records found.</p>

                ) : (

                  <div style={{ overflowX: 'auto' }}>

                    <table

                      style={{

                        width: '100%',

                        borderCollapse: 'collapse',

                      }}

                    >

                      <thead>

                        <tr>

                          <th>Staff Code</th>

                          <th>Name</th>

                          <th>Role</th>

                          <th>Specialization</th>

                          <th>Department</th>

                          <th>Status</th>

                        </tr>

                      </thead>

                      <tbody>

                        {staff.map((staffMember) => (

                          <tr key={staffMember.id}>

                            <td>{staffMember.staff_code}</td>

                            <td>{staffMember.full_name}</td>

                            <td>{staffMember.role}</td>

                            <td>{staffMember.specialization ?? '—'}</td>

                            <td>{departmentName(staffMember.department_id)}</td>

                            <td>

                              <span

                                className={getStatusClass(staffMember.status)}

                              >

                                {staffMember.status}

                              </span>

                            </td>

                          </tr>

                        ))}

                      </tbody>

                    </table>

                  </div>

                )}

              </section>

            ) : (

              <section className="panel">

                <div className="panel-heading">

                  <div>

                    <h2>{activePage}</h2>

                    <p>Development in progress</p>

                  </div>

                </div>

                <p>

                  This module will be implemented in its planned development

                  phase.

                </p>

              </section>

            )}

          </section>

        )}
        </Suspense>

      </main>



      {appointmentToDelete && (

        <div

          className="appointment-modal-backdrop"

          role="presentation"

          onMouseDown={(event) => {

            if (

              event.target === event.currentTarget &&

              !deletingAppointmentId

            ) {

              setAppointmentToDelete(null)

            }

          }}

        >

          <section

            className="appointment-confirm-dialog"

            role="dialog"

            aria-modal="true"

            aria-labelledby="delete-appointment-title"

            aria-describedby="delete-appointment-description"

          >

            <div className="appointment-confirm-icon" aria-hidden="true">

              !

            </div>

            <p className="appointment-dialog-eyebrow">

              APPOINTMENT MANAGEMENT

            </p>

            <h2 id="delete-appointment-title">Delete appointment?</h2>

            <p id="delete-appointment-description">

              You are about to permanently delete the appointment for{' '}

              <strong>{patientName(appointmentToDelete.patient_id)}</strong> on{' '}

              <strong>

                {formatDateTime(appointmentToDelete.appointment_time)}

              </strong>.

            </p>

            <div className="appointment-dialog-note">

              <strong>The patient record will not be deleted.</strong>

              <span>Only this appointment booking will be removed.</span>

            </div>

            {appointmentsError && (

              <p className="appointment-dialog-error" role="alert">

                {appointmentsError}

              </p>

            )}

            <div className="appointment-dialog-actions">

              <button

                type="button"

                className="date-button"

                disabled={deletingAppointmentId !== null}

                onClick={() => {

                  setAppointmentToDelete(null)

                  setAppointmentsError('')

                }}

              >

                Keep appointment

              </button>

              <button

                type="button"

                className="appointment-confirm-delete"

                disabled={deletingAppointmentId !== null}

                onClick={() => void handleDeleteAppointment()}

              >

                {deletingAppointmentId === appointmentToDelete.id

                  ? 'Deleting...'

                  : 'Delete appointment'}

              </button>

            </div>

          </section>

        </div>

      )}

    </div>

  )

}



export default App