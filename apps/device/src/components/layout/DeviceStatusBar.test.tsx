import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { DeviceStatusBar } from './DeviceStatusBar'

const NOW = new Date(2026, 8, 17, 21, 47)

describe('DeviceStatusBar', () => {
  it('shows the clock and connection without developer telemetry', () => {
    const html = renderToStaticMarkup(
      <DeviceStatusBar connection="connected" widgetCount={3} columns={2} rows={4} now={NOW} />,
    )

    // Conectado: só a marca (o texto fica para leitores de tela), sem rótulo visível.
    expect(html).toContain('Nexus Core conectado')
    expect(html).not.toContain('>Nexus Core<')
    expect(html).not.toContain('PERFIL')
    expect(html).toContain('21:47')
    // Telemetria de layout saiu da vista normal (ruído de desenvolvedor)
    expect(html).not.toContain('3w')
    expect(html).not.toContain('2×4')
  })

  it('shows layout telemetry when debug is enabled', () => {
    const html = renderToStaticMarkup(
      <DeviceStatusBar connection="connected" widgetCount={3} columns={2} rows={4} now={NOW} debug />,
    )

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
    expect(html).not.toContain('device-topbar__avatar') // o nome já basta, sem selo com a inicial
    expect(html).toContain('title="Maria, 75 anos"')
  })

  it('shows offline when the socket is not connected', () => {
    const html = renderToStaticMarkup(
      <DeviceStatusBar connection="offline" widgetCount={0} columns={2} rows={4} now={NOW} />,
    )

    expect(html).toContain('Offline')
  })

  it('shows a short date next to the clock and no heavy chrome', () => {
    const html = renderToStaticMarkup(
      <DeviceStatusBar connection="connected" widgetCount={0} columns={2} rows={4} now={NOW} />,
    )

    expect(html).toContain('qui, 17 set')
    expect(html).toContain('class="device-topbar"')
    expect(html).not.toContain('border-bottom')
  })
})
