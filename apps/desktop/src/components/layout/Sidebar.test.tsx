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

  it('keeps the top-left navbar free of the graphic logo mark', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    expect(markup).not.toContain('viewBox="0 0 256 256"')
    expect(markup).toContain('>Nexus</div>')
  })
})
