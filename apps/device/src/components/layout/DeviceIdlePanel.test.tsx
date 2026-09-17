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
    expect(html).toContain('Conectado ao Nexus Core')
  })

  it('renders the desktop QR when VITE_DESKTOP_URL is set', () => {
    vi.stubEnv('VITE_DESKTOP_URL', 'http://192.168.0.10:5174/')
    const html = renderToStaticMarkup(<DeviceIdlePanel connection="connected" now={NOW} />)

    expect(html).toContain('Abra o Desktop')
    expect(html).toContain('<svg')
  })

  it('falls back to the chat hint when no desktop URL is configured', () => {
    vi.stubEnv('VITE_DESKTOP_URL', '')
    const html = renderToStaticMarkup(<DeviceIdlePanel connection="offline" now={NOW} />)

    expect(html).toContain('Peça um widget pelo chat no Desktop')
    expect(html).not.toContain('Abra o Desktop')
    expect(html).toContain('Sem conexão com o Nexus Core')
  })
})
