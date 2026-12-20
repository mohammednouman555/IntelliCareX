export type Patient = {
  id: string
  patient_code: string
  full_name: string
  date_of_birth: string
  gender: string
  phone: string | null
  department: string
  status: string
  created_at: string
}

export type PatientInput = {
  patient_code: string
  full_name: string
  date_of_birth: string
  gender: string
  phone?: string | null
  department: string
  status: string
}

export type Department = {
  id: string
  name: string
  code: string
  description: string | null
  capacity: number
  hospital_id: string | null
  created_at: string
}

export type DepartmentInput = {
  name: string
  code: string
  description?: string | null
  capacity: number
  hospital_id?: string | null
}

export type Staff = {
  id: string
  staff_code: string
  full_name: string
  role: string
  specialization: string | null
  phone: string | null
  department_id: string
  status: string
  created_at: string
}

export type StaffInput = {
  staff_code: string
  full_name: string
  role: string
  specialization?: string | null
  phone?: string | null
  department_id: string
  status: string
}

export type Bed = {
  id: string
  bed_code: string
  ward: string
  bed_type: string
  status: string
  department_id: string
  created_at: string
}

export type BedInput = {
  bed_code: string
  ward: string
  bed_type: string
  status: string
  department_id: string
}

export type Appointment = {
  id: string
  patient_id: string
  doctor_id: string
  department_id: string
  appointment_time: string
  appointment_type: string
  status: string
  notes: string | null
  created_at: string
}

export type AppointmentInput = {
  patient_id: string
  doctor_id: string
  department_id: string
  appointment_time: string
  appointment_type: string
  status: string
  notes?: string | null
}

export type Admission = {
  id: string
  patient_id: string
  bed_id: string
  admission_time: string
  discharge_time: string | null
  status: string
  reason: string | null
  created_at: string
}

export type AdmissionInput = {
  patient_id: string
  bed_id: string
  admission_time: string
  discharge_time?: string | null
  status: string
  reason?: string | null
}

export type DepartmentActivity = {
  department_id: string
  department_name: string
  department_code: string
  capacity: number
  total_beds: number
  occupied_beds: number
  available_beds: number
  utilization_percentage: number
}

export type DashboardSummary = {
  total_patients: number
  total_departments: number
  total_staff: number
  total_beds: number
  available_beds: number
  occupied_beds: number
  scheduled_appointments: number
  active_admissions: number
  department_activity: DepartmentActivity[]
}

export type Hospital = {
  id: string
  name: string
  code: string
  city: string
  created_at: string
}
