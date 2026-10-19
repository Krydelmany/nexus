import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import type { UserProfile } from '../../types/desktop'
import { Sidebar } from './Sidebar'

const PROFILE: UserProfile = {
  id: 'p1',
  first_name: 'Giovani',
  last_name: 'Moraes',
  birthdate: '2000-01-01',
  name: 'Giovani Moraes',
  age_range: 'adult',
  visual_needs: 'standard',
  tech_familiarity: 'high',
  interaction_style: 'balanced',
  context: '',
  notes: '',
}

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

  it('draws every nav icon as outline, with only the Nexus core diamond filled', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    const navIcons = markup.match(/<svg class="nexus-sidebar__icon"[\s\S]*?<\/svg>/g) ?? []
    expect(navIcons.length).toBeGreaterThanOrEqual(7)
    for (const icon of navIcons) expect(icon).toContain('stroke-width="1.75"')
    expect(markup.match(/fill="currentColor" stroke="none"/g)).toHaveLength(1)
    // Assistente is the four-point spark.
    expect(markup).toContain('M12 2.8c.7 5.2 3.9 8.4 9.2 9.2')
  })

  it('shows only the lowercase nexus wordmark (no symbol) and no connection badge', () => {
    const offline = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )
    const online = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} connected />
      </ThemeProvider>,
    )

    // Logotipo "nexus" com o x (cruzamento das fitas) em destaque — sem o lettering técnico NEXUS.
    expect(offline).not.toContain('viewBox="0 0 514 84"')
    expect(offline).toContain('role="img" aria-label="Nexus"')
    expect(offline).toContain('ne<span class="nexus-wordmark__x">x</span>us')
    expect(offline).not.toContain('>DESKTOP<')
    // O símbolo já aparece no chat, no device e nas prévias: a navbar fica só com o logotipo.
    expect(offline).not.toContain('viewBox="0 0 256 256"')
    // A conexão vive no próprio logotipo (CSS) e no texto para leitores de tela — sem bolinha nem rótulo.
    expect(offline).not.toContain('mark-dot')
    expect(online).not.toContain('mark-dot')
    expect(offline).toContain('nexus-sidebar--offline')
    expect(online).toContain('nexus-sidebar--online')
    expect(offline).toContain('Reconectando ao Nexus Core')
    expect(online).toContain('Nexus conectado')
  })

  it('keeps the navbar mark still while the assistant works (the chat already shows the orbit)', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} connected />
      </ThemeProvider>,
    )

    expect(markup).not.toContain('nexus-logo__ribbons--orbit')
  })

  it('shows the profile as an initials avatar, and a + when there is no profile', () => {
    const withProfile = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={PROFILE} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )
    const withoutProfile = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    expect(withProfile).toMatch(/data-testid="profile-avatar"[^>]*>GM</)
    expect(withoutProfile).toMatch(/data-testid="profile-avatar"[^>]*><svg[^>]*><path d="M12 5v14M5 12h14"/)
  })

  it('tags every nav icon with its hover gesture and keeps the original shapes', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="dashboard" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    for (const gesture of ['spin', 'tile', 'bar', 'plug', 'wobble', 'line', 'track', 'knob', 'nudge']) {
      expect(markup).toContain(`nav-anim-${gesture}`)
    }
    // Sliders: trilho inteiro com o vão no lugar do botão, como o desenho antigo (4→13 · 17→20).
    expect(markup).toContain('d="M4 7h16" stroke-dasharray="9 4 16"')
    expect(markup).toContain('d="M4 17h16" stroke-dasharray="3 4 16"')
  })
})
