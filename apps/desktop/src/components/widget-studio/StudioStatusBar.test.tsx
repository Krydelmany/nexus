import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { StudioStatusBar } from './StudioStatusBar'

function renderBar(overrides: Partial<Parameters<typeof StudioStatusBar>[0]> = {}) {
  return renderToStaticMarkup(
    <ThemeProvider>
      <StudioStatusBar connected widgetCount={4} columns={4} now={new Date(2026, 8, 23, 20, 41)} {...overrides} />
    </ThemeProvider>,
  )
}

describe('StudioStatusBar', () => {
  it('mirrors the real device status: brand, profile, meta, clock and connection', () => {
    const markup = renderBar({ profile: { name: 'Giovani Claro', age_range: 'adult' } as never })

    expect(markup).toContain('NEXUS')
    expect(markup).toContain('Giovani')
    expect(markup).toContain('4 widgets · 4 colunas')
    expect(markup).toContain('20:41')
    expect(markup).toContain('data-connected="true"')
  })

  it('pluralizes a single widget and shows the device offline', () => {
    const markup = renderBar({ connected: false, widgetCount: 1 })

    expect(markup).toContain('1 widget · 4 colunas')
    expect(markup).toContain('data-connected="false"')
  })
})
