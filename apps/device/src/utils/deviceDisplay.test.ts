import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { isDeviceSettingsPayload, keepsDarkSurface } from './deviceDisplay'

describe('device display', () => {
  it('accepts the payload the Core sends and rejects anything else', () => {
    expect(isDeviceSettingsPayload({ appearance: 'follow', desktop_mode: 'light', aura: true, mode: 'light' })).toBe(true)
    expect(isDeviceSettingsPayload({ mode: 'sepia', aura: true })).toBe(false)
    expect(isDeviceSettingsPayload({ mode: 'dark' })).toBe(false)
    expect(isDeviceSettingsPayload(null)).toBe(false)
  })

  it('keeps media, weather, AI widgets and skinned widgets dark in light mode', () => {
    expect(keepsDarkSurface({ type: 'media_player' } as Widget)).toBe(true)
    expect(keepsDarkSurface({ type: 'weather' } as Widget)).toBe(true)
    expect(keepsDarkSurface({ type: 'html' } as Widget)).toBe(true)
    expect(keepsDarkSurface({ type: 'button_grid', _skin_html: '<p>' } as unknown as Widget)).toBe(true)
    expect(keepsDarkSurface({ type: 'timer' } as Widget)).toBe(false)
    expect(keepsDarkSurface({ type: 'button_grid' } as Widget)).toBe(false)
  })
})

describe('display from the Core payload', () => {
  it('reads the background style and night dim, falling back to defaults', async () => {
    const { displayFromPayload, isNightTime } = await import('./deviceDisplay')
    const base = { appearance: 'follow', desktop_mode: 'dark', aura: true, mode: 'dark' } as const

    expect(displayFromPayload({ ...base, background: 'aurora', night_dim: true }))
      .toEqual({ mode: 'dark', aura: true, background: 'aurora', nightDim: true })
    expect(displayFromPayload({ ...base } as never))
      .toEqual({ mode: 'dark', aura: true, background: 'plain', nightDim: false })

    expect(isNightTime(new Date(2026, 9, 15, 22, 0))).toBe(true)
    expect(isNightTime(new Date(2026, 9, 15, 5, 59))).toBe(true)
    expect(isNightTime(new Date(2026, 9, 15, 6, 0))).toBe(false)
    expect(isNightTime(new Date(2026, 9, 15, 21, 59))).toBe(false)
  })
})
