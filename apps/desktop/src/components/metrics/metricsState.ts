import type { MetricsAction, MetricsState } from './metricsTypes'

export const INITIAL_METRICS_STATE: MetricsState = {
  phase: 'initial-loading',
  data: null,
  refreshError: null,
  refreshing: false,
  activeRequestId: null,
  lastRefresh: null,
}

export function metricsReducer(state: MetricsState, action: MetricsAction): MetricsState {
  switch (action.type) {
    case 'request':
      return {
        ...state,
        activeRequestId: action.requestId,
        refreshing: state.phase !== 'initial-loading',
        refreshError: null,
      }
    case 'success':
      if (action.requestId !== state.activeRequestId) return state
      if (action.data.empty) {
        return {
          phase: 'empty',
          data: null,
          refreshError: null,
          refreshing: false,
          activeRequestId: null,
          lastRefresh: action.receivedAt,
        }
      }
      return {
        phase: 'ready',
        data: action.data,
        refreshError: null,
        refreshing: false,
        activeRequestId: null,
        lastRefresh: action.receivedAt,
      }
    case 'failure':
      if (action.requestId !== state.activeRequestId) return state
      if (state.data) {
        return {
          ...state,
          refreshing: false,
          refreshError: 'Não foi possível atualizar agora.',
          activeRequestId: null,
        }
      }
      if (state.phase === 'empty') {
        return {
          ...state,
          refreshing: false,
          refreshError: 'Não foi possível atualizar agora.',
          activeRequestId: null,
        }
      }
      return {
        phase: 'initial-error',
        data: null,
        refreshError: null,
        refreshing: false,
        activeRequestId: null,
        lastRefresh: state.lastRefresh,
      }
  }
}
