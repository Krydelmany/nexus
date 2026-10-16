import { describe, expect, it } from 'vitest'
import { healthSummary, formatCount } from './metricsSummary'
import { METRICS_FIXTURE } from './metricsFixtures'
import type { MetricsData } from './metricsTypes'

describe('healthSummary', () => {
  it('says everything is fine when nothing failed', () => {
    const calm: MetricsData = {
      llm: { ...METRICS_FIXTURE.llm, errors: 0 },
      fast_path: { ...METRICS_FIXTURE.fast_path, errors: 0 },
      tick: METRICS_FIXTURE.tick,
      api_health: { ...METRICS_FIXTURE.api_health, by_domain: [{ domain: 'api.open-meteo.com', ok: 5, fail: 0, avg_ms: 200 }] },
    }

    expect(healthSummary(calm)).toEqual({
      tone: 'good',
      title: 'Tudo funcionando bem',
      detail: 'Nenhuma falha nesta janela de atividade.',
    })
  })

  it('lists what needs attention in plain language', () => {
    const summary = healthSummary(METRICS_FIXTURE)

    expect(summary.tone).toBe('attention')
    expect(summary.title).toBe('Alguns pontos pedem atenção')
    expect(summary.detail).toBe('1 pedido à IA falhou, 1 comando no dispositivo falhou, 1 consulta externa falhou.')
  })

  it('formats counts the Brazilian way', () => {
    expect(formatCount(39756)).toBe('39.756')
  })
})
