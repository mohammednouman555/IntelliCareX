import type { LoginResponse, User } from '../types/auth'
import { setAccessToken, clearAccessToken, getAccessToken } from './auth'

const API_V1_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000') + '/api/v1'

async function parseError(response: Response): Promise<never> {
  let message = 'Authentication request failed.'
  try {
    const body = await response.json()
    if (typeof body.detail === 'string') message = body.detail
    else if (typeof body.error?.message === 'string') message = body.error.message
  } catch {
    // Use the fallback message when the response is not JSON.
  }
  throw new Error(message)
}

export const authApi = {
  async login(username: string, password: string): Promise<LoginResponse> {
    const response = await fetch(API_V1_URL + '/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    })
    if (!response.ok) await parseError(response)
    const data = (await response.json()) as LoginResponse
    setAccessToken(data.access_token)
    return data
  },

  async me(): Promise<User> {
    const token = getAccessToken()
    if (!token) throw new Error('You are not signed in.')
    const response = await fetch(API_V1_URL + '/auth/me', {
      headers: { Authorization: 'Bearer ' + token },
    })
    if (!response.ok) {
      if (response.status === 401) clearAccessToken()
      await parseError(response)
    }
    return (await response.json()) as User
  },

  logout(): void {
    clearAccessToken()
  },
}
