import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { DeviceScreen } from './DeviceScreen'
import { NightDim } from './NightDim'

describe('NightDim', () => {
  it('only darkens the screen at night', () => {
    expect(renderToStaticMarkup(<NightDim now={new Date(2026, 9, 15, 23, 0)} />)).toContain('data-active="true"')
    expect(renderToStaticMarkup(<NightDim now={new Date(2026, 9, 15, 14, 0)} />)).not.toContain('data-active')
  })

  it('is mounted only when the option is on, and the background style reaches the screen', () => {
    const props = { layout: null, connection: 'connected' as const, onAction: () => {}, onConfigEdit: () => {}, onHtmlStateSave: () => {} }
    const off = renderToStaticMarkup(<DeviceScreen {...props} display={{ mode: 'dark', aura: true, background: 'dots', nightDim: false }} />)
    const on = renderToStaticMarkup(<DeviceScreen {...props} display={{ mode: 'light', aura: true, background: 'aurora', nightDim: true }} />)

    expect(off).not.toContain('night-dim')
    expect(off).toContain('data-background="dots"')
    expect(on).toContain('class="night-dim"')
    expect(on).toContain('data-background="aurora"')
  })
})
