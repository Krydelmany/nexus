import { describe, expect, it } from 'vitest'
import type { ActivityEvent } from './activityApi'
import {
  appendOlder,
  countByFilter,
  describeEvent,
  eventChips,
  formatDayLabel,
  formatDuration,
  groupByDay,
  isProblem,
  matchesFilter,
  matchesQuery,
  mergeLiveEvent,
  MAX_LIVE_EVENTS,
  reconcilePage,
} from './activityModel'

function event(overrides: Partial<ActivityEvent> = {}): ActivityEvent {
  return {
    id: overrides.id ?? Math.random().toString(36).slice(2),
    ts: new Date(2026, 9, 16, 12, 0).toISOString(),
    category: 'panel',
    kind: 'resize_widget',
    title: 'Widget redimensionado',
    actor: 'user',
    severity: 'info',
    ...overrides,
  }
}

describe('filters', () => {
  const panel = event({ category: 'panel' })
  const assistant = event({ category: 'assistant', actor: 'assistant' })
  const offline = event({ category: 'device', actor: 'device', severity: 'warning', title: 'Dispositivo desconectado' })
  const failed = event({ category: 'assistant', severity: 'error', title: 'O assistente não conseguiu responder' })

  it('treats warnings and errors as problems, whatever their category', () => {
    expect(isProblem(panel)).toBe(false)
    expect(isProblem(offline)).toBe(true)
    expect(isProblem(failed)).toBe(true)
  })

  it('matches by category and by "problems"', () => {
    expect(matchesFilter(panel, 'all')).toBe(true)
    expect(matchesFilter(panel, 'panel')).toBe(true)
    expect(matchesFilter(assistant, 'panel')).toBe(false)
    expect(matchesFilter(offline, 'problems')).toBe(true)
    expect(matchesFilter(offline, 'device')).toBe(true)
    expect(matchesFilter(assistant, 'problems')).toBe(false)
  })

  it('counts each filter, so the chips can say how much is behind them', () => {
    expect(countByFilter([panel, assistant, offline, failed])).toEqual({
      all: 4, panel: 1, assistant: 2, device: 1, problems: 2,
    })
  })

  it('searches ignoring case and accents, in the title, the detail and who did it', () => {
    const resized = event({ title: 'Widget redimensionado', detail: "Redimensionando 'Relógio' para large" })

    expect(matchesQuery(resized, '')).toBe(true)
    expect(matchesQuery(resized, 'RELOGIO')).toBe(true)
    expect(matchesQuery(resized, 'voce')).toBe(true) // ator "Você"
    expect(matchesQuery(resized, 'timer')).toBe(false)
  })
})

describe('live events', () => {
  it('puts a new event on top and ignores one it already has', () => {
    const first = event({ id: 'a' })
    const second = event({ id: 'b' })

    expect(mergeLiveEvent([first], second).map(e => e.id)).toEqual(['b', 'a'])
    expect(mergeLiveEvent([second, first], second).map(e => e.id)).toEqual(['b', 'a'])
  })

  it('keeps the list bounded', () => {
    const many = Array.from({ length: MAX_LIVE_EVENTS }, (_, i) => event({ id: `e${i}` }))

    const merged = mergeLiveEvent(many, event({ id: 'new' }))

    expect(merged).toHaveLength(MAX_LIVE_EVENTS)
    expect(merged[0].id).toBe('new')
  })
})

describe('reconciling pages', () => {
  const at = (id: string, hour: number) => event({ id, ts: new Date(2026, 9, 16, hour, 0).toISOString() })

  it('keeps a live event that arrived while the first page was loading, on top', () => {
    const merged = reconcilePage([at('live', 14)], [at('b', 12), at('a', 11)])

    expect(merged.map(e => e.id)).toEqual(['live', 'b', 'a'])
  })

  it('does not duplicate an event the page already has', () => {
    const merged = reconcilePage([at('b', 12)], [at('b', 12), at('a', 11)])

    expect(merged.map(e => e.id)).toEqual(['b', 'a'])
  })

  it('drops what the Core no longer has (the journal was cleared)', () => {
    expect(reconcilePage([at('gone', 9)], [])).toEqual([])
  })

  it('appends an older page without repeating ids', () => {
    const merged = appendOlder([at('b', 12), at('a', 11)], [at('a', 11), at('z', 8)])

    expect(merged.map(e => e.id)).toEqual(['b', 'a', 'z'])
  })
})

describe('days', () => {
  const now = new Date(2026, 9, 16, 15, 0)

  it('names today and yesterday and spells out older days', () => {
    expect(formatDayLabel(new Date(2026, 9, 16, 1, 0), now)).toBe('Hoje')
    expect(formatDayLabel(new Date(2026, 9, 15, 23, 59), now)).toBe('Ontem')
    expect(formatDayLabel(new Date(2026, 9, 12, 9, 0), now)).toMatch(/^Segunda-feira, 12 de outubro$/i)
  })

  it('adds the year only for another year', () => {
    expect(formatDayLabel(new Date(2025, 11, 31, 9, 0), now)).toContain('2025')
  })

  it('groups consecutive events by local day, keeping their order', () => {
    const today1 = event({ id: '1', ts: new Date(2026, 9, 16, 14, 0).toISOString() })
    const today2 = event({ id: '2', ts: new Date(2026, 9, 16, 9, 0).toISOString() })
    const yesterday = event({ id: '3', ts: new Date(2026, 9, 15, 22, 0).toISOString() })

    const days = groupByDay([today1, today2, yesterday], now)

    expect(days.map(d => d.label)).toEqual(['Hoje', 'Ontem'])
    expect(days[0].events.map(e => e.id)).toEqual(['1', '2'])
    expect(days[1].events.map(e => e.id)).toEqual(['3'])
  })

  it('does not break on a date it cannot read', () => {
    const days = groupByDay([event({ ts: 'ontem à noite' })], now)

    expect(days[0].label).toBe('Sem data')
  })
})

describe('assistant requests', () => {
  it('shows who approved it, the risk, the fallback and how long it took', () => {
    const chips = eventChips(event({
      kind: 'assistant_request',
      meta: { auto_approve: false, risk: 'high', fallback: true, ms: 1234 },
    }))

    expect(chips).toEqual(['Aguardou sua aprovação', 'Risco alto', 'Modelo reserva', '1,2 s'])
  })

  it('says "applied automatically" when it needed no approval, and stays quiet about low risk', () => {
    expect(eventChips(event({ kind: 'assistant_request', meta: { auto_approve: true, risk: 'low', ms: 300 } })))
      .toEqual(['Aplicado automaticamente', '300 ms'])
  })

  it('has no chips for events that are not assistant requests', () => {
    expect(eventChips(event({ meta: { auto_approve: true } }))).toEqual([])
    expect(formatDuration(999)).toBe('999 ms')
    expect(formatDuration(2500)).toBe('2,5 s')
  })
})

describe('describeEvent', () => {
  it('is one pasteable line with date, severity, what happened and who did it', () => {
    const line = describeEvent(event({
      ts: new Date(2026, 9, 16, 12, 5).toISOString(),
      title: 'Dispositivo desconectado',
      detail: 'sem sinal',
      actor: 'device',
      severity: 'warning',
    }))

    expect(line).toBe('16/10/2026 12:05 [aviso] Dispositivo desconectado — sem sinal (Dispositivo)')
  })
})
