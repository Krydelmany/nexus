import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { EmptyStateGreeting } from './EmptyStateGreeting'

afterEach(() => vi.useRealTimers())

describe('EmptyStateGreeting', () => {
  it('keeps a calm, fixed morning welcome in a clean chat', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-09-01T09:00:00'))

    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <EmptyStateGreeting name="Giovani" onQuickAction={vi.fn()} />
      </ThemeProvider>,
    )

    expect(markup).toContain('Bom dia, Giovani.')
    expect(markup).toContain('Comece por uma ação rápida ou descreva o que deseja no dispositivo.')
    expect(markup).toContain('Pomodoro')
    expect(markup).toContain('Clima em São Paulo')
    expect(markup).toContain('Monitor do sistema')
    expect(markup).toContain('data-quick-action="pomodoro.create"')
    expect(markup).toContain('data-quick-action="weather.get"')
    expect(markup).toContain('data-quick-action="system_stats.get"')
    expect(markup).not.toContain('SUGESTÕES RÁPIDAS')
    expect(markup).not.toContain('EXPLORAR POR CATEGORIA')
    expect(markup).not.toContain('Produtividade')
    expect(markup).not.toContain('nexus-logo__ribbons--orbit')
    expect(markup).not.toContain('msgInSpring')
  })

  it('greets without a name when there is no profile', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-09-01T21:00:00'))

    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <EmptyStateGreeting name="" onQuickAction={vi.fn()} />
      </ThemeProvider>,
    )

    expect(markup).toContain('Boa noite.')
    expect(markup).not.toContain('Boa noite,')
  })
})
