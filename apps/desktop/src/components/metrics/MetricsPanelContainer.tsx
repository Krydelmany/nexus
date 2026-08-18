import { useCallback, useEffect, useReducer, useRef } from 'react'
import { SERVER_URL } from '../../config'
import { MetricsExperience } from './MetricsExperience'
import { INITIAL_METRICS_STATE, metricsReducer } from './metricsState'
import type { MetricsData } from './metricsTypes'
import './metrics.css'

const REFRESH_INTERVAL = 15_000

export function MetricsPanel() {
  const [state, dispatch] = useReducer(metricsReducer, INITIAL_METRICS_STATE)
  const mountedRef = useRef(false)
  const requestIdRef = useRef(0)

  const fetchMetrics = useCallback(async () => {
    const requestId = ++requestIdRef.current
    dispatch({ type: 'request', requestId })
    try {
      const response = await fetch(`${SERVER_URL}/api/metrics?tail=2000`)
      if (!response.ok) throw new Error(`Metrics request failed with ${response.status}`)
      const data = await response.json() as MetricsData
      if (!mountedRef.current) return
      dispatch({ type: 'success', requestId, data, receivedAt: new Date() })
    } catch {
      if (mountedRef.current) dispatch({ type: 'failure', requestId })
    }
  }, [])

  useEffect(() => {
    mountedRef.current = true
    void fetchMetrics()
    const interval = window.setInterval(() => void fetchMetrics(), REFRESH_INTERVAL)
    return () => {
      mountedRef.current = false
      window.clearInterval(interval)
    }
  }, [fetchMetrics])

  return (
    <MetricsExperience
      state={state}
      onRetry={fetchMetrics}
      onRefresh={fetchMetrics}
    />
  )
}
