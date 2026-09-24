import { describe, expect, it } from 'vitest'
import { GRID_GEOMETRY } from 'shared-types'
import type { Widget } from 'shared-types'
import {
  anchorFromPoint,
  centeredAnchor,
  dropPreviewRect,
  pointerFromDrag,
  resolveDropAnchor,
  resolvePointerAnchor,
  widgetFootprint,
} from './widgetDrag'

const widgets = [
  { id: 'media-1', type: 'media_player', size: 'large', gridColumn: 0, gridRow: 0 },
  { id: 'clock-1', type: 'clock', size: 'medium', gridColumn: 2, gridRow: 0 },
  { id: 'battery-1', type: 'battery', size: 'small', gridColumn: 2, gridRow: 1 },
] as Widget[]

// Grade 4 colunas no palco 800 de largura: célula = (780 - 3*10) / 4 = 187.5
// Passo = 187.5 + 10 = 197.5; centro da célula = 10 + 187.5/2 + col * 197.5
const GRID_H = GRID_GEOMETRY.GRID_HEIGHT + GRID_GEOMETRY.PADDING * 2
const stagedRect = { left: 0, top: 0, width: GRID_GEOMETRY.STAGE_WIDTH, height: GRID_H }
const colCenter = (column: number) => GRID_GEOMETRY.PADDING + 187.5 / 2 + column * 197.5
const rowCenter = (row: number) => GRID_GEOMETRY.PADDING + GRID_GEOMETRY.ROW_HEIGHT / 2 + row * (GRID_GEOMETRY.ROW_HEIGHT + GRID_GEOMETRY.GAP)

describe('widget drag helpers', () => {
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

  it('maps a viewport point to the grid cell under it', () => {
    expect(anchorFromPoint({ x: colCenter(0), y: rowCenter(0) }, stagedRect, 4)).toEqual({ column: 0, row: 0 })
    expect(anchorFromPoint({ x: colCenter(2), y: rowCenter(2) }, stagedRect, 4)).toEqual({ column: 2, row: 2 })
    expect(anchorFromPoint({ x: colCenter(3), y: rowCenter(3) }, stagedRect, 4)).toEqual({ column: 3, row: 3 })
  })

  it('converts the scaled point back to grid coordinates', () => {
    // Palco reduzido a 50%: o ponto no centro da célula (2,2) em viewport é metade.
    const scaled = { left: 0, top: 0, width: GRID_GEOMETRY.STAGE_WIDTH / 2, height: GRID_H / 2 }
    const point = { x: colCenter(2) / 2, y: rowCenter(2) / 2 }
    expect(anchorFromPoint(point, scaled, 4)).toEqual({ column: 2, row: 2 })
  })

  it('returns null for points outside the grid', () => {
    expect(anchorFromPoint({ x: -20, y: 50 }, stagedRect, 4)).toBeNull()
    expect(anchorFromPoint({ x: 50, y: -20 }, stagedRect, 4)).toBeNull()
    expect(anchorFromPoint({ x: GRID_GEOMETRY.STAGE_WIDTH + 5, y: 50 }, stagedRect, 4)).toBeNull()
    expect(anchorFromPoint({ x: 50, y: GRID_H + 5 }, stagedRect, 4)).toBeNull()
    expect(anchorFromPoint({ x: 50, y: 50 }, { left: 0, top: 0, width: 0, height: 0 }, 4)).toBeNull()
  })

  it('derives the pointer from the activator event plus delta', () => {
    const event = { clientX: 100, clientY: 40 } as PointerEvent
    expect(pointerFromDrag(event, { x: 20, y: -10 })).toEqual({ x: 120, y: 30 })
    expect(pointerFromDrag(null, { x: 1, y: 1 })).toBeNull()
    expect(pointerFromDrag({ type: 'keydown' } as unknown as Event, { x: 1, y: 1 })).toBeNull()
  })
})
