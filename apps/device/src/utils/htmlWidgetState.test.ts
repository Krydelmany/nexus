import { describe, expect, it } from 'vitest'
import {
  htmlWidgetStatesEqual,
  MAX_HTML_WIDGET_STATE_BYTES,
  mergePendingHtmlWidgetStates,
  normalizeHtmlWidgetState,
} from './htmlWidgetState'

describe('normalizeHtmlWidgetState', () => {
  it('accepts and detaches regular interactive JSON state', () => {
    const source = {
      version: 1,
      checked: [true, false],
      strokes: [{ color: '#fff', points: [[0.1, 0.2], [0.3, 0.4]] }],
    }

    const normalized = normalizeHtmlWidgetState(source)
    expect(normalized).toEqual(source)
    source.checked[0] = false
    expect(normalized?.checked).toEqual([true, false])
  })

  it('rejects non-object roots and values outside JSON', () => {
    expect(normalizeHtmlWidgetState([])).toBeNull()
    expect(normalizeHtmlWidgetState(null)).toBeNull()
    expect(normalizeHtmlWidgetState({ value: Number.NaN })).toBeNull()
    expect(normalizeHtmlWidgetState({ callback: () => undefined })).toBeNull()
  })

  it('rejects excessive depth and encoded size', () => {
    let nested: Record<string, unknown> = {}
    for (let index = 0; index < 14; index += 1) nested = { child: nested }

    expect(normalizeHtmlWidgetState(nested)).toBeNull()
    expect(normalizeHtmlWidgetState({ text: 'x'.repeat(MAX_HTML_WIDGET_STATE_BYTES) })).toBeNull()
  })

  it('recognizes a restore echoed back without creating a new state revision', () => {
    expect(htmlWidgetStatesEqual(
      { version: 1, checked: [true] },
      { version: 1, checked: [true] },
    )).toBe(true)
    expect(htmlWidgetStatesEqual(
      { version: 1, checked: [false] },
      { version: 1, checked: [true] },
    )).toBe(false)
  })

  it('keeps an unconfirmed local revision over an older server snapshot', () => {
    const serverLayout = {
      columns: 2 as const,
      widgets: [
        { id: 'checklist', type: 'html' as const, html: '<button>Item</button>', _state: { checked: [false] } },
        { id: 'title', type: 'text' as const, content: 'Hoje' },
      ],
    }
    const pending = new Map([['checklist', { checked: [true] }]])

    const merged = mergePendingHtmlWidgetStates(serverLayout, pending)

    expect(merged.widgets[0]).toMatchObject({ _state: { checked: [true] } })
    expect(merged.widgets[1]).toBe(serverLayout.widgets[1])
  })
})
