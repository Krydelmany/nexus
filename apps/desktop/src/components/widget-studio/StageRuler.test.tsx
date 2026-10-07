import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { StageRuler } from './StageRuler'
import { formatWidgetSpan } from './stageRulerState'

const clock: Widget = {
  id: 'clock-1',
  type: 'clock',
  label: 'Relógio',
  size: 'medium',
  use_24h: true,
  show_seconds: false,
  show_date: true,
  gridColumn: 2,
  gridRow: 0,
} as Widget

describe('StageRuler', () => {
  it('marks every column and row of the grid outside the panel', () => {
    const markup = renderToStaticMarkup(<StageRuler columns={4} selectedWidget={null} />)

    expect(markup).toContain('stage-ruler--top')
    expect(markup).toContain('stage-ruler--left')
    // Sem seleção, nenhuma marca acende.
    expect(markup).not.toContain('data-active="true"')
    // 4 colunas + 4 linhas.
    expect(markup.match(/<span/g) ?? []).toHaveLength(8)
  })

  it('lights the span of the selected widget', () => {
    const markup = renderToStaticMarkup(<StageRuler columns={4} selectedWidget={clock} />)

    // O relógio ocupa 2×1 em C3–L1: duas colunas e uma linha ativas.
    expect(markup.match(/data-active="true"/g) ?? []).toHaveLength(3)
    expect(markup).toContain('left:62.34375%')
  })

  it('clamps the span to the grid when the layout has two columns', () => {
    const wide: Widget = { ...clock, size: 'banner', gridColumn: 0 } as Widget
    const markup = renderToStaticMarkup(<StageRuler columns={2} selectedWidget={wide} />)

    expect(markup.match(/<span/g) ?? []).toHaveLength(6)
    expect(markup.match(/data-active="true"/g) ?? []).toHaveLength(4)
  })
})

describe('formatWidgetSpan', () => {
  it('formats the cota used by the studio', () => {
    expect(formatWidgetSpan({ column: 2, row: 0, columns: 2, rows: 1 })).toBe('C3–4 · L1–1 · 2×1')
    expect(formatWidgetSpan({ column: 0, row: 1, columns: 1, rows: 3 })).toBe('C1–1 · L2–4 · 1×3')
  })
})
