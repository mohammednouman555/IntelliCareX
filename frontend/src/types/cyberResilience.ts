export interface SecurityAnomaly {
  event_id: number
  timestamp: string
  user: string
  event_type: string
  failed_logins: number
  records_accessed: number
  api_requests: number
  outside_normal_hours: boolean
  is_anomaly: boolean
  anomaly_score: number
  risk_level: 'Low' | 'Medium' | 'High' | 'Critical'
  risk_score: number
  reasons: string[]
}

export interface CyberRiskSummary {
  critical: number
  high: number
  medium: number
  low: number
}

export interface CyberResilienceResponse {
  data_source: string
  total_events: number
  total_anomalies: number
  risk_summary: CyberRiskSummary
  anomalies: SecurityAnomaly[]
}