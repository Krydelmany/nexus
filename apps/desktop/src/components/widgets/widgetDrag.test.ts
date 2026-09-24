import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import {
  cellDroppableId,
  centeredAnchor,
  dropPreviewRect,
  parseCellDroppableId,
  resolveDropAnchor,
  resolvePointerAnchor,
  widgetFootprint,
} from './widgetDrag'

const widgets = [
  { id: 'media-1', type: 'media_player', size: 'large', gridColumn: 0, gridRow: 0 },
  { id: 'clock-1', type: 'clock', size: 'medium', gridColumn: 2, gridRow: 0 },
  { id: 'battery-1', type: 'battery', size: 'small', gridColumn: 2, gridRow: 1 },
] as Widget[]

describe('widget drag helpers', () => {
  it('round-trips droppable cell ids', () => {
    expect(cellDroppableId(2, 3)).toBe('grid-cell:2:3')
    expect(parseCellDroppableId('grid-cell:2:3')).toEqual({ column: 2, row: 3 })
  })

  it('rejects malformed droppable ids', () => {
    expect(parseCellDroppableId(undefined)).toBeNull()
    expect(parseCellDroppableId('grid-cell:x:1')).toBeNull()
    expect(parseCellDroppableId('other:1:1')).toBeNull()
    expect(parseCellDroppableId(3)).toBeNull()
  })

  it('computes the footprint clamped to the grid', () => {
    expect(widgetFootprint(widgets[0], 4)).toEqual({ columns: 2, rows: 2 })
    expect(widgetFootprint({ id: 's', type: 'clock', size: 'screen' } as Widget, 2))
      .toEqual({ columns: 2, rows: 4 })
  })

  it('accepts a free anchor and rejects current/occupied/out-of-bounds ones', () => {
    const media = widgets[0]
    expect(resolveDropAnchor(widgets, media, { column: 2, row: 2 }, 4)).toEqual({ column: 2, row: 2 })
    expect(resolveDropAnchor(widgets, media, { column: 0, row: 0 }, 4)).toBeNull()
    expect(resolveDropAnchor(widgets, media, { column: 2, row: 0 }, 4)).toBeNull()
    expect(resolveDropAnchor(widgets, media, { column: 3, row: 0 }, 4)).toBeNull()
    expect(resolveDropAnchor(widgets, media, { column: 3, row: 3 }, 4)).toBeNull()
  })

  it('builds the preview rect with clamp at the edges', () => {
    const media = widgets[0]
    expect(dropPreviewRect(media, { column: 2, row: 2 }, 4))
      .toEqual({ column: 2, row: 2, columns: 2, rows: 2 })
    expect(dropPreviewRect(media, { column: 3, row: 3 }, 4))
      .toEqual({ column: 3, row: 3, columns: 1, rows: 1 })
  })

  it('centers the anchor on the pointer cell, independent of the grab point', () => {
    const media = widgets[0] // 2×2
    // Ponteiro na coluna 1, linha 0 → widget centrado cobrindo (0,0)..(1,1)
    expect(centeredAnchor({ column: 1, row: 0 }, media, 4)).toEqual({ column: 0, row: 0 })
    // Ponteiro na coluna 2, linha 2 → widget em (1,1)..(2,2)
    expect(centeredAnchor({ column: 2, row: 2 }, media, 4)).toEqual({ column: 1, row: 1 })
    // Perto da borda: clamp para não estourar a grade
    expect(centeredAnchor({ column: 0, row: 0 }, media, 4)).toEqual({ column: 0, row: 0 })
    expect(centeredAnchor({ column: 3, row: 3 }, media, 4)).toEqual({ column: 2, row: 2 })
    // 1×1 fica exatamente na célula do ponteiro
    const battery = widgets[2]
    expect(centeredAnchor({ column: 3, row: 3 }, battery, 4)).toEqual({ column: 3, row: 3 })
  })

  it('falls back to the pointer cell when the centered anchor collides', () => {
    // media 2×2 (0,0), clock 2×1 (2,0), battery 1×1 (2,1): centralizar sobre
    // (2,2) cobre (1,1)-(2,2) e bate no clock; a própria célula (2,2) está livre.
    const widgets = [
      { id: 'media-1', type: 'media_player', size: 'large', gridColumn: 0, gridRow: 0 },
      { id: 'clock-1', type: 'clock', size: 'medium', gridColumn: 2, gridRow: 0 },
      { id: 'battery-1', type: 'battery', size: 'small', gridColumn: 2, gridRow: 1 },
    ] as Widget[]
    const media = widgets[0]
    expect(resolvePointerAnchor(widgets, media, { column: 2, row: 2 }, 4)).toEqual({ column: 2, row: 2 })
    // Centralizado válido tem preferência.
    expect(resolvePointerAnchor(widgets, media, { column: 2, row: 3 }, 4)).toEqual({ column: 1, row: 2 })
    // Sem saída possível → null.
    expect(resolvePointerAnchor(widgets, media, { column: 2, row: 0 }, 4)).toBeNull()
  })
})
