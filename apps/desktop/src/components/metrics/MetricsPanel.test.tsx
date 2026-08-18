import { createElement } from 'react'
import type { ComponentType } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import * as MetricsModule from './MetricsPanel'
import { METRICS_FIXTURE } from './metricsFixtures'
import { INITIAL_METRICS_STATE, metricsReducer } from './metricsState'
import type { MetricsState } from './metricsTypes'

interface ExperienceProps {
  state: Record<string, unknown>
  onRetry: () => void
  onRefresh: () => void
  refreshing?: boolean
}

interface HelpProps {
  open: boolean
  onClose: () => void
  returnFocusRef: { current: HTMLButtonElement | null }
}

const Experience = (MetricsModule as unknown as {
  MetricsExperience?: ComponentType<ExperienceProps>
}).MetricsExperience

const HelpDialog = (MetricsModule as unknown as {
  MetricsHelpDialog?: ComponentType<HelpProps>
}).MetricsHelpDialog

function renderExperience(state: Record<string, unknown>): string {
  if (!Experience) return ''
  return renderToStaticMarkup(
    createElement(
      ThemeProvider,
      null,
      createElement(Experience, {
        state,
        onRetry: vi.fn(),
        onRefresh: vi.fn(),
      }),
    ),
  )
}

describe('Metrics experience', () => {
  it('renders a full structural skeleton only for the initial load', () => {
    const markup = renderExperience({
      phase: 'initial-loading',
      data: null,
      refreshError: null,
    })

    expect(markup).toContain('aria-busy="true"')
    expect(markup).toContain('Operação recente')
    expect(markup.match(/data-skeleton-evidence="true"/g)).toHaveLength(4)
    expect(markup.match(/data-skeleton-section="true"/g)).toHaveLength(4)
  })

  it('shows sample denominators and current layout in the evidence strip', () => {
    const markup = renderExperience({
      phase: 'ready',
      data: METRICS_FIXTURE,
      refreshError: null,
    })
    const governanceCard = markup.match(/<article class="metrics-evidence-card">([\s\S]*?)<\/article>/)?.[0] ?? ''

    expect(markup).toContain('Operação recente')
    expect(markup).toContain('3 chamadas')
    expect(markup).toContain('50% em 2 chamadas')
    expect(governanceCard).toContain('2 ações classificadas')
    expect(markup).toContain('4 alterações')
    expect(markup).toContain('2 widgets agora')
    expect(markup).not.toContain('1 widget agora')
    expect(markup).toContain('120 eventos observados')
  })

  it('does not present the historical layout as the current widget count', () => {
    const markup = renderExperience({
      phase: 'ready',
      data: {
        ...METRICS_FIXTURE,
        layout: {
          total: METRICS_FIXTURE.layout.total,
          op_counts: METRICS_FIXTURE.layout.op_counts,
          last_state: METRICS_FIXTURE.layout.last_state,
        },
      },
      refreshError: null,
    })

    expect(markup).toContain('estado atual indisponível')
    expect(markup).not.toContain('1 widget agora')
  })

  it('keeps the four technical sections collapsed by default', () => {
    const markup = renderExperience({
      phase: 'ready',
      data: METRICS_FIXTURE,
      refreshError: null,
    })

    expect(markup.match(/data-metrics-section="true"/g)).toHaveLength(4)
    expect(markup).toContain('IA e governança')
    expect(markup).toContain('Device e runtime')
    expect(markup).toContain('Integrações externas')
    expect(markup).toContain('Eventos recentes')
    expect(markup).not.toContain('data-metrics-section="true" open=""')
  })

  it('keeps raw event payloads out of the primary event row', () => {
    const markup = renderExperience({
      phase: 'ready',
      data: METRICS_FIXTURE,
      refreshError: null,
    })
    const primaryRows = [...markup.matchAll(/<summary[^>]*data-event-summary="true"[^>]*>(.*?)<\/summary>/gs)]
      .map(match => match[1])
      .join(' ')

    expect(primaryRows).toContain('60 ciclos')
    expect(primaryRows).toContain('Layout atualizado')
    expect(primaryRows).not.toContain('payload-detalhado')
    expect(primaryRows).not.toContain('durations_ms')
  })

  it('renders distinct empty, initial-error, and stale-refresh states', () => {
    const empty = renderExperience({ phase: 'empty', data: null, refreshError: null })
    const initialError = renderExperience({ phase: 'initial-error', data: null, refreshError: null })
    const stale = renderExperience({
      phase: 'ready',
      data: METRICS_FIXTURE,
      refreshError: 'Não foi possível atualizar agora.',
    })

    expect(empty).toContain('Ainda não há eventos')
    expect(initialError).toContain('Não foi possível carregar as métricas')
    expect(initialError).toContain('Tentar novamente')
    expect(stale).toContain('Dados anteriores preservados')
    expect(stale).toContain('3 chamadas')
  })

  it('preserves previous data when a refresh fails', () => {
    const lastRefresh = new Date('2026-08-17T16:05:00+00:00')
    const current: MetricsState = {
      phase: 'ready',
      data: METRICS_FIXTURE,
      refreshError: null,
      refreshing: true,
      activeRequestId: 1,
      lastRefresh,
    }
    const next = metricsReducer(current, { type: 'failure', requestId: 1 })

    expect(next.data).toBe(METRICS_FIXTURE)
    expect(next.phase).toBe('ready')
    expect(next.refreshError).toBe('Não foi possível atualizar agora.')
    expect(next.lastRefresh).toBe(lastRefresh)
  })

  it('ignores success and failure responses from older refresh requests', () => {
    const newerData = {
      ...METRICS_FIXTURE,
      period: { ...METRICS_FIXTURE.period, event_count: 121 },
    }
    const olderData = {
      ...METRICS_FIXTURE,
      period: { ...METRICS_FIXTURE.period, event_count: 119 },
    }
    const acceptedAt = new Date('2026-08-17T16:06:00+00:00')
    let state: MetricsState = INITIAL_METRICS_STATE

    state = metricsReducer(state, { type: 'request', requestId: 1 })
    state = metricsReducer(state, { type: 'request', requestId: 2 })
    state = metricsReducer(state, {
      type: 'success',
      requestId: 2,
      data: newerData,
      receivedAt: acceptedAt,
    })
    const acceptedState = state

    state = metricsReducer(state, {
      type: 'success',
      requestId: 1,
      data: olderData,
      receivedAt: new Date('2026-08-17T16:07:00+00:00'),
    })
    state = metricsReducer(state, { type: 'failure', requestId: 1 })

    expect(state).toBe(acceptedState)
    expect(state.data).toBe(newerData)
    expect(state.refreshError).toBeNull()
    expect(state.lastRefresh).toBe(acceptedAt)
  })
})

describe('Metrics help dialog', () => {
  it('explains scope and terminology with accessible dialog semantics', () => {
    if (!HelpDialog) {
      expect(HelpDialog).toBeTypeOf('function')
      return
    }
    const markup = renderToStaticMarkup(
      createElement(
        ThemeProvider,
        null,
        createElement(HelpDialog, {
          open: true,
          onClose: vi.fn(),
          returnFocusRef: { current: null },
        }),
      ),
    )

    expect(markup).toContain('role="dialog"')
    expect(markup).toContain('aria-modal="true"')
    expect(markup).toContain('Entender as métricas')
    expect(markup).toContain('últimos 2.000 eventos')
    for (const term of ['Média', 'p95', 'Autoaprovação', 'Risco', 'Fast path', 'Tick', 'API health']) {
      expect(markup).toContain(term)
    }
    expect(markup).toContain('não são um rastreamento causal')
  })
})
