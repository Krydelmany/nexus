import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { canMoveWidgetTo, moveTargetsForWidget } from './widgetPlacement'

const large = {
  id: 'large',
  type: 'timer',
  label: 'Timer',
  size: 'large',
  gridColumn: 0,
  gridRow: 0,
} as Widget

const small = {
  id: 'small',
  type: 'timer',
  label: 'Atalho',
  size: 'small',
  gridColumn: 2,
  gridRow: 0,
} as Widget

describe('widget placement', () => {
  it('rejects destinations that collide with another widget footprint', () => {
    expect(canMoveWidgetTo([large, small], large, 4, 1, 0)).toBe(false)
    expect(canMoveWidgetTo([large, small], large, 4, 2, 0)).toBe(false)
    expect(canMoveWidgetTo([large, small], large, 4, 2, 1)).toBe(true)
  })

  it('rejects positions that would leave the fixed device canvas', () => {
    expect(canMoveWidgetTo([large], large, 4, 3, 0)).toBe(false)
    expect(canMoveWidgetTo([large], large, 4, 0, 3)).toBe(false)
  })

  it('does not offer the current location as a move target', () => {
    const current = moveTargetsForWidget([large], large, 4).find(target => (
      target.column === 0 && target.row === 0
    ))
    expect(current?.available).toBe(false)
  })
})
