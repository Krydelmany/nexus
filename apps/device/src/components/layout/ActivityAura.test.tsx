import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import indexCss from './aura.css?raw'
import { IDLE_ACTIVITY } from '../../utils/activityController'
import { ActivityAura } from './ActivityAura'
import { DeviceScreen } from './DeviceScreen'
import { DeviceStatusBar } from './DeviceStatusBar'

describe('ActivityAura', () => {
  it('is mounted but dark and hidden from assistive tech while idle', () => {
    const html = renderToStaticMarkup(<ActivityAura view={IDLE_ACTIVITY} />)

    expect(html).toContain('data-phase="idle"')
    expect(html).toContain('aria-hidden="true"')
    expect(html).not.toContain('data-kind')
  })

  it('exposes the phase and kind so CSS can pick the right light', () => {
    const html = renderToStaticMarkup(
      <ActivityAura view={{ phase: 'working', kind: 'skin', targetWidgetId: 'media-1' }} />,
    )

    expect(html).toContain('data-phase="working"')
    expect(html).toContain('data-kind="skin"')
  })

  it('sits on the device screen without ever capturing touch', () => {
    const html = renderToStaticMarkup(
      <DeviceScreen
        layout={null}
        connection="connected"
        activity={{ phase: 'working', kind: 'chat', targetWidgetId: null }}
        onAction={() => {}}
        onConfigEdit={() => {}}
        onHtmlStateSave={() => {}}
      />,
    )

    expect(html).toContain('class="aura"')
    expect(html).toContain('data-phase="working"')
    expect(indexCss).toMatch(/\.aura\s*\{[^}]*pointer-events:\s*none/)
  })

  it('only animates with transform and opacity, with no blur on the full-screen layer', () => {
    const auraBlocks = indexCss.match(/\.aura[^{]*\{[^}]*\}/g)?.join('\n') ?? ''

    expect(auraBlocks).not.toMatch(/backdrop-filter|filter:\s*blur/)
    expect(indexCss).toMatch(/@keyframes auraSpin\s*\{\s*to\s*\{\s*transform:\s*rotate\(360deg\)/)
  })

  it('has a still fallback for reduced motion and slow devices', () => {
    expect(indexCss).toMatch(/\.aura\[data-eco\] \.aura__spin\s*\{\s*animation:\s*none/)
    expect(indexCss).toMatch(/prefers-reduced-motion: reduce\)\s*\{\s*\.aura \.aura__spin\s*\{\s*animation:\s*none/)
  })
})

describe('status bar mark while the Nexus works', () => {
  it('spins the ribbons only when busy', () => {
    const idle = renderToStaticMarkup(<DeviceStatusBar connection="connected" widgetCount={0} columns={2} rows={4} />)
    const busy = renderToStaticMarkup(<DeviceStatusBar connection="connected" widgetCount={0} columns={2} rows={4} busy />)

    expect(idle).not.toContain('nexus-logo__ribbons--orbit')
    expect(busy).toContain('nexus-logo__ribbons--orbit')
  })
})
