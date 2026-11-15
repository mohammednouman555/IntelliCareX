export type User = {
  id: string
  username: string
  email: string
  full_name: string
  role: 'Admin' | 'HospitalAdmin' | 'Doctor' | 'Nurse' | 'Receptionist'
  hospital_id: string | null
  is_active: boolean
}

export type LoginResponse = {
  access_token: string
  token_type: string
  user: User
}
