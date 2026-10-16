import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { DeviceIdlePanel } from './DeviceIdlePanel'

const NOW = new Date(2026, 8, 17, 21, 47)

afterEach(() => {
  vi.unstubAllEnvs()
})

describe('DeviceIdlePanel', () => {
  it('shows the clock, date and connection state', () => {
    vi.stubEnv('VITE_DESKTOP_URL', '')
    const html = renderToStaticMarkup(<DeviceIdlePanel connection="connected" now={NOW} />)

    expect(html).toContain('21:47')
    expect(html).toContain('setembro')
    // Conectado é o normal: a tela ociosa não anuncia isso.
    expect(html).not.toContain('Conectado ao Nexus Core')
  })

  it('greets the active profile by first name and by time of day', () => {
    vi.stubEnv('VITE_DESKTOP_URL', '')

    expect(renderToStaticMarkup(<DeviceIdlePanel connection="connected" name="Giovani" now={NOW} />))
      .toContain('Boa noite, Giovani')
    expect(renderToStaticMarkup(<DeviceIdlePanel connection="connected" now={NOW} />))
      .toContain('>Boa noite<')
    expect(renderToStaticMarkup(<DeviceIdlePanel connection="connected" name="Giovani" now={new Date(2026, 8, 17, 8, 5)} />))
      .toContain('Bom dia, Giovani')
  })

  it('renders the desktop QR when VITE_DESKTOP_URL is set', () => {
    vi.stubEnv('VITE_DESKTOP_URL', 'http://192.168.0.10:5174/')
    const html = renderToStaticMarkup(<DeviceIdlePanel connection="connected" now={NOW} />)

    expect(html).toContain('Abra o Desktop')
    expect(html).toContain('http://192.168.0.10:5174/')
    expect(html).toContain('<svg')
  })

  it('renders one QR per URL when VITE_DESKTOP_URLS is set', () => {
    vi.stubEnv('VITE_DESKTOP_URLS', 'http://10.42.0.1:5174,http://10.20.24.134:5174')
    const html = renderToStaticMarkup(<DeviceIdlePanel connection="connected" now={NOW} />)

    expect(html).toContain('http://10.42.0.1:5174')
    expect(html).toContain('http://10.20.24.134:5174')
  })

  it('falls back to the chat hint when no desktop URL is configured', () => {
    vi.stubEnv('VITE_DESKTOP_URL', '')
    const html = renderToStaticMarkup(<DeviceIdlePanel connection="offline" now={NOW} />)

    expect(html).toContain('Peça um widget pelo chat no Desktop')
    expect(html).not.toContain('Abra o Desktop')
    expect(html).toContain('Sem conexão com o Nexus Core')
  })
})
