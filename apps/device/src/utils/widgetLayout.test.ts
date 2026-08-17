import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { getWidgetLayoutMetrics } from 'shared-types'

const timer = (size: Widget['size']): Widget => ({
  id: 'timer-1',
  type: 'timer',
  duration: 1500,
  remaining: 1500,
  running: false,
  mode: 'countdown',
  size,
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
