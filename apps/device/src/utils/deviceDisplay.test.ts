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

  it('keeps skinned widgets and AI widgets with fixed colors dark in light mode', () => {
    expect(keepsDarkSurface({ type: 'html' } as Widget)).toBe(true)
    expect(keepsDarkSurface({ type: 'button_grid', _skin_html: '<p>' } as unknown as Widget)).toBe(true)
    expect(keepsDarkSurface({ type: 'media_player', _skin_html: '<p>' } as unknown as Widget)).toBe(true)
    // Nativos pintam com tokens: mídia e clima acompanham o modo claro.
    expect(keepsDarkSurface({ type: 'media_player' } as Widget)).toBe(false)
    expect(keepsDarkSurface({ type: 'weather' } as Widget)).toBe(false)
    expect(keepsDarkSurface({ type: 'timer' } as Widget)).toBe(false)
    expect(keepsDarkSurface({ type: 'button_grid' } as Widget)).toBe(false)
  })

  it('lets AI widgets painted only with tokens follow light mode', () => {
    const html = (css: string) => ({ type: 'html', html: `<style>${css}</style><p>oi</p>` } as Widget)
    const tokens = 'body{background:var(--surface-1);color:var(--text-primary)}'

    expect(keepsDarkSurface(html(tokens))).toBe(false)
    expect(keepsDarkSurface(html(`${tokens}.b{border:1px solid color-mix(in srgb, var(--text-primary) 8%, transparent)}`))).toBe(false)
    // Entidade HTML não é cor.
    expect(keepsDarkSurface({ type: 'html', html: `<style>${tokens}</style><p>&#8226; item</p>` } as Widget)).toBe(false)

    // O caso real: fundo translúcido e texto em hex claro fixo.
    expect(keepsDarkSurface(html('body{background:rgba(255,255,255,0.028);color:var(--text-primary)}.q{color:#B9BFC6}'))).toBe(true)
    expect(keepsDarkSurface(html(`${tokens}.x{fill:#fff}`))).toBe(true)
    expect(keepsDarkSurface(html(`${tokens}.x{color: white}`))).toBe(true)
    expect(keepsDarkSurface(html(`${tokens}.x{background:hsl(200 50% 50%)}`))).toBe(true)
    // Sem token nenhum, não há o que trocar.
    expect(keepsDarkSurface(html('p{font-size:20px}'))).toBe(true)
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
