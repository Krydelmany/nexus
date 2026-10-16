import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { StudioStatusBar } from './StudioStatusBar'
import { formatShortDate } from '../../utils/deviceClock'

function renderBar(overrides: Partial<Parameters<typeof StudioStatusBar>[0]> = {}) {
  return renderToStaticMarkup(
    <ThemeProvider>
      <StudioStatusBar connected now={new Date(2026, 8, 23, 20, 41)} {...overrides} />
    </ThemeProvider>,
  )
}

describe('StudioStatusBar', () => {
  it('mirrors the device top bar: brand, first name, short date and clock', () => {
    const markup = renderBar({ profile: { name: 'Giovani Claro', age_range: 'adult' } as never })

    expect(markup).toContain('studio-statusbar__mark')
    expect(markup).toContain('>Giovani<')
    expect(markup).toContain(formatShortDate(new Date(2026, 8, 23)))
    expect(markup).toContain('20:41')
    // Telemetria de layout não aparece na tela do aparelho.
    expect(markup).not.toContain('colunas')
    expect(markup).not.toContain('Offline')
  })

  it('labels the device offline like the real top bar', () => {
    const markup = renderBar({ connected: false })

    expect(markup).toContain('data-connected="false"')
    expect(markup).toContain('Offline')
  })

  it('formats the date like the device ("qua, 23 set")', () => {
    expect(formatShortDate(new Date(2026, 8, 23))).toBe('qua, 23 set')
  })
})
