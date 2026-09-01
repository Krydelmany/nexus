import { createElement, createRef, type ComponentProps } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { ChatPanel } from './ChatPanel'
import { ChatModelPicker } from './ChatModelPicker'

function panel(overrides: Partial<ComponentProps<typeof ChatPanel>> = {}) {
  return renderToStaticMarkup(createElement(ThemeProvider, null, createElement(ChatPanel, {
    connected: false, chatHistory: [], isGenerating: false, promptInput: 'Olá',
    setPromptInput: vi.fn(), handleSend: vi.fn(async () => {}), handleStop: vi.fn(),
    clearChatHistory: vi.fn(), chatEndRef: createRef<HTMLDivElement>(),
    handleQuickAction: vi.fn(async () => ({ status: 'success' as const })),
    pendingActions: [], approveAction: vi.fn(async () => true), deviceWidgets: [],
    thinkingStep: null, streamingContent: null, streamingMessageId: null, ...overrides,
  })))
}

describe('chat availability', () => {
  it('explains recovery offline instead of leaving an endless model loading state', () => {
    const markup = panel()
    expect(markup).toContain('Nexus Core')
    expect(markup).toContain('automaticamente')
    expect(markup).not.toContain('Carregando modelo...')
    expect(markup).toContain('Modelo indisponível')
  })

  it('gives the send control an accessible name and disables it offline despite a draft', () => {
    const markup = panel()
    const send = markup.match(/<button[^>]*aria-label="Enviar mensagem"[^>]*>/)?.[0]
    expect(send).toBeDefined()
    expect(send).toContain('disabled=""')
    expect(send).toContain('cursor:not-allowed')
  })

  it('offers native quick additions beside the composer before there is history', () => {
    const markup = panel({ connected: true })
    expect(markup).toContain('data-quick-action="pomodoro.create"')
    expect(markup).toContain('data-quick-action="weather.get"')
    expect(markup).toContain('data-quick-action="system_stats.get"')
  })

  it('has readable content at first render, before any introduction effect runs', () => {
    const markup = panel()
    expect(markup).not.toContain('opacity:0;transition:opacity')
  })

  it('renders a disabled model control with a meaningful offline label', () => {
    const markup = renderToStaticMarkup(createElement(ThemeProvider, null,
      createElement(ChatModelPicker, { connected: false })))
    expect(markup).toContain('Modelo indisponível')
    expect(markup).toContain('disabled=""')
    expect(markup).not.toContain('Carregando')
  })
})
