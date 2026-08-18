export interface MetricCount {
  count: number
}

export interface MetricsData {
  empty?: boolean
  period?: {
    first: string
    last: string
    event_count: number
  }
  llm?: {
    total: number
    errors: number
    auto_approve_rate: number
    risk_distribution?: {
      low: number
      medium: number
      high: number
      critical: number
    }
    latency_mean_ms: number
    latency_p95_ms: number
    gemini_mean_ms: number
    tokens_in_mean: number
    tokens_out_mean: number
    tool_count_mean?: number | null
    instrumented_count?: number
    cohorts?: Array<{
      model: string
      prompt_version: string
      total: number
      errors: number
      tool_count_mean: number | null
      instrumented_count: number
      tokens_in_mean: number
      gemini_mean_ms: number
      last_seen: string
    }>
    top_plugins: Array<{ plugin: string; count: number }>
  }
  fast_path?: {
    total: number
    errors: number
    latency_mean_ms: number
    latency_p95_ms: number
    top_commands: Array<{ command: string; count: number }>
  }
  tick?: {
    total: number
    error_rate: number
    duration_mean_ms: number
    duration_p95_ms: number
    slowest_plugins: Array<{ plugin: string; avg_max_ms: number }>
  }
  api_health?: {
    total: number
    success_rate: number
    latency_mean_ms: number
    latency_p95_ms: number
    by_domain: Array<{ domain: string; ok: number; fail: number; avg_ms: number }>
  }
  layout?: {
    total: number
    current_widget_count?: number | null
    op_counts: Record<string, number>
    last_state: Array<Record<string, unknown>> | null
  }
  recent_events?: Array<Record<string, unknown>>
}

export type MetricsPhase = 'initial-loading' | 'ready' | 'empty' | 'initial-error'

export interface MetricsState {
  phase: MetricsPhase
  data: MetricsData | null
  refreshError: string | null
  refreshing: boolean
  activeRequestId: number | null
  lastRefresh: Date | null
}

export type MetricsAction =
  | { type: 'request'; requestId: number }
  | { type: 'success'; requestId: number; data: MetricsData; receivedAt: Date }
  | { type: 'failure'; requestId: number }
