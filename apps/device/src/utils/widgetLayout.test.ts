import { describe, expect, it } from 'vitest'
import type { Widget, WidgetSize } from 'shared-types'
import {
  DEFAULT_WIDGET_SIZE,
  GRID_GEOMETRY,
  SIZE_HEIGHT,
  WIDGET_SIZE_DIMENSIONS,
  getWidgetLayoutMetrics,
} from 'shared-types'

const timer = (size: Widget['size']): Widget => ({
  id: 'timer-1',
  type: 'timer',
  duration: 1500,
  remaining: 1500,
  running: false,
  mode: 'countdown',
  size,
})

const EXPECTED_PRESETS: Record<WidgetSize, { cols: number; rows: number }> = {
  small: { cols: 1, rows: 1 },
  medium: { cols: 2, rows: 1 },
  wide: { cols: 3, rows: 1 },
  full: { cols: 4, rows: 1 },
  tall: { cols: 1, rows: 2 },
  large: { cols: 2, rows: 2 },
  big: { cols: 3, rows: 2 },
  banner: { cols: 4, rows: 2 },
  column: { cols: 1, rows: 3 },
  portrait: { cols: 2, rows: 3 },
  hero: { cols: 4, rows: 3 },
  screen: { cols: 4, rows: 4 },
}

describe('widget size presets', () => {
  it('exposes twelve presets with heights derived from the canonical grid', () => {
    expect(WIDGET_SIZE_DIMENSIONS).toEqual(EXPECTED_PRESETS)
    expect(Object.keys(WIDGET_SIZE_DIMENSIONS)).toHaveLength(12)

    for (const size of Object.keys(EXPECTED_PRESETS) as WidgetSize[]) {
      const { rows } = EXPECTED_PRESETS[size]
      const expectedHeight = rows * GRID_GEOMETRY.ROW_HEIGHT + (rows - 1) * GRID_GEOMETRY.GAP
      expect(SIZE_HEIGHT[size]).toBe(expectedHeight)
    }
  })

  it('offers a known preset for every default widget size', () => {
    for (const size of Object.values(DEFAULT_WIDGET_SIZE)) {
      expect(WIDGET_SIZE_DIMENSIONS[size]).toBeDefined()
      expect(SIZE_HEIGHT[size]).toBeGreaterThan(0)
    }
  })

  it('computes metrics for the new three-row presets', () => {
    const hero = getWidgetLayoutMetrics(timer('hero'), 4, { '--ui-scale': '1.3' })
    expect(hero.rows).toBe(3)
    expect(hero.height).toBe(320)
    expect(hero.width).toBe(780)
    expect(hero.contentScale).toBe(1.22)
    expect(hero.primaryScale).toBe(1.3)
    expect(hero.compactForScale).toBe(false)

    const portrait = getWidgetLayoutMetrics(timer('portrait'), 4)
    expect(portrait.rows).toBe(3)
    expect(portrait.height).toBe(320)
    expect(portrait.width).toBe(385)
  })
})

describe('getWidgetLayoutMetrics', () => {
  it('keeps the profile scale but caps secondary content by physical height', () => {
    const metrics = getWidgetLayoutMetrics(
      timer('large'),
      4,
      { '--ui-scale': '1.3' },
    )

    expect(metrics.requestedScale).toBe(1.3)
    expect(metrics.contentScale).toBe(1.15)
    expect(metrics.primaryScale).toBe(1.25)
    expect(metrics.compactForScale).toBe(true)
    expect(metrics.height).toBe(210)
    expect(metrics.width).toBe(385)
  })

  it('uses a stricter budget for one-row cards', () => {
    const metrics = getWidgetLayoutMetrics(timer('medium'), 4, { '--ui-scale': '1.3' })

    expect(metrics.contentScale).toBe(1.08)
    expect(metrics.primaryScale).toBe(1.15)
    expect(metrics.height).toBe(100)
  })

  it('allows the full requested scale when the widget occupies the screen', () => {
    const metrics = getWidgetLayoutMetrics(timer('screen'), 4, { '--ui-scale': '1.3' })

    expect(metrics.contentScale).toBe(1.3)
    expect(metrics.primaryScale).toBe(1.3)
    expect(metrics.compactForScale).toBe(false)
  })

  it('leaves standard profiles and iframe auto-fit widgets untouched', () => {
    const standard = getWidgetLayoutMetrics(timer('large'), 4)
    const html = getWidgetLayoutMetrics({
      id: 'html-1', type: 'html', html: '<div />', size: 'medium',
    }, 4, { '--ui-scale': '1.3' })

    expect(standard.contentScale).toBe(1)
    expect(standard.isScaled).toBe(false)
    expect(html.contentScale).toBe(1.3)
    expect(html.primaryScale).toBe(1.3)
  })
})
