import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { Sidebar } from './Sidebar'

describe('Sidebar widget navigation', () => {
  it('exposes one Widgets route and no separate Skins route', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="widgets" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    expect(markup.match(/>Widgets</g)).toHaveLength(1)
    expect(markup).not.toContain('>Skins<')
    expect(markup).toMatch(/<button[^>]*aria-label="Widgets"[^>]*aria-current="page"/)
  })

  it('announces Configurações as the current page only when settings is active', () => {
    const activeMarkup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="settings" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )
    const inactiveMarkup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    expect(activeMarkup).toMatch(/<button[^>]*aria-label="Abrir configurações"[^>]*aria-current="page"/)
    expect(inactiveMarkup).toMatch(/<button[^>]*aria-label="Abrir configurações"(?![^>]*aria-current)/)
  })

  it('renders solid glyphs for Assistente, Widgets and Plugins', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    expect(markup).toContain('M7 4h10a4 4 0 0 1 4 4v5')
    expect(markup).toContain('M12 8l2.5 2.5L12 13')
    expect(markup).toContain('fill-rule="evenodd"')
    expect(markup).toContain('M17.5 14v7M14 17.5h7')
    expect(markup).toContain('fill="currentColor"')
  })

  it('shows the NEXUS wordmark without the graphic logo mark', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    expect(markup).not.toContain('viewBox="0 0 256 256"')
    expect(markup).toContain('viewBox="0 0 514 84"')
    expect(markup).toContain('aria-label="Nexus"')
    expect(markup).toContain('>DESKTOP</div>')
    // The NEXUS text logo stays monochrome even in the default Escuro theme.
    expect(markup).toContain('color:#FFFFFF')
    expect(markup).not.toContain('url(#')
  })
})
