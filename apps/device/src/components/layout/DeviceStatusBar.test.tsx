import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { DeviceStatusBar } from './DeviceStatusBar'

const NOW = new Date(2026, 8, 17, 21, 47)

describe('DeviceStatusBar', () => {
  it('shows the clock, connection and layout telemetry', () => {
    const html = renderToStaticMarkup(
      <DeviceStatusBar connection="connected" widgetCount={3} columns={2} rows={4} now={NOW} />,
    )

    expect(html).toContain('Nexus Core')
    expect(html).toContain('21:47')
    expect(html).toContain('3w')
    expect(html).toContain('2×4')
  })

  it('shows the reconnecting state with the active profile first name', () => {
    const html = renderToStaticMarkup(
      <DeviceStatusBar
        connection="reconnecting"
        profile={{ id: 'maria-75', name: 'Maria, 75 anos' }}
        widgetCount={0}
        columns={2}
        rows={4}
        now={NOW}
      />,
    )

    expect(html).toContain('Reconectando')
    // A régua mostra só o primeiro nome; o nome completo fica no title (tooltip)
    expect(html).toContain('>Maria</span>')
    expect(html).toContain('title="Maria, 75 anos"')
  })

  it('shows offline when the socket is not connected', () => {
    const html = renderToStaticMarkup(
      <DeviceStatusBar connection="offline" widgetCount={0} columns={2} rows={4} now={NOW} />,
    )

    expect(html).toContain('Offline')
  })
})
