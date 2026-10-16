import { createElement, createRef } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { ChatMessage } from '../../types/desktop'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { THEMES, type ThemeKey } from '../../themes'
import { buildDisplayMessages } from '../../utils/chatMessageFlow'
import { ChatPanel } from './ChatPanel'
import chatStylesheet from './chat.css?raw'

function renderPanel({
  chatHistory = [],
  streamingContent = null,
  streamingMessageId = null,
  promptInput = '',
}: {
  chatHistory?: ChatMessage[]
  streamingContent?: string | null
  streamingMessageId?: string | null
  promptInput?: string
}): string {
  return renderToStaticMarkup(
    createElement(
      ThemeProvider,
      null,
      createElement(ChatPanel, {
        connected: true,
        chatHistory,
        isGenerating: streamingContent !== null,
        promptInput,
        setPromptInput: vi.fn(),
        handleSend: vi.fn(async () => {}),
        handleStop: vi.fn(),
        clearChatHistory: vi.fn(),
        chatEndRef: createRef<HTMLDivElement>(),
        handleQuickAction: vi.fn(async () => ({ status: 'success' as const })),
        pendingActions: [],
        approveAction: vi.fn(async () => true),
        deviceWidgets: [],
        thinkingStep: null,
        streamingContent,
        streamingMessageId,
      }),
    ),
  )
}

describe('streaming message handoff', () => {
  it('keeps the same message identity when streaming becomes final', () => {
    const history: ChatMessage[] = [{ role: 'user', content: 'Olá' }]
    const during = buildDisplayMessages(history, 'Resposta', 'stream-1')
    const after = buildDisplayMessages(
      [...history, { id: 'stream-1', role: 'model', content: 'Resposta' }],
      null,
      null,
    )

    expect(during.at(-1)).toMatchObject({ id: 'stream-1', isStreaming: true })
    expect(after.at(-1)).toMatchObject({ id: 'stream-1' })
    expect(after.at(-1)?.isStreaming).toBeUndefined()
  })

  it('keeps the response readable while the Markdown renderer loads', () => {
    const markup = renderPanel({
      chatHistory: [{
        role: 'model',
        content: '**Resposta** disponível durante o carregamento',
      }],
    })

    expect(markup).toContain('data-markdown-loading="true"')
    expect(markup).toContain('Resposta')
  })

  it('keeps the sticky chat composer opaque on the theme surface', () => {
    const markup = renderPanel({})

    expect(markup).toContain('--chat-composer-bg:#1C1C1E')
    expect(markup).toContain('class="chat__dock"')
    // O degradê da doca usa a cor do tema (var(--nx-surface)), não branco/preto fixos.
    expect(chatStylesheet).toMatch(/\.chat__dock \{[^}]*var\(--nx-surface\)/s)
  })

  it('lets dropdown overlays escape the chat composer', () => {
    const markup = renderPanel({})

    expect(markup).toContain('class="chat-composer input-focus"')
    expect(chatStylesheet).not.toMatch(/\.chat-composer \{[^}]*overflow:\s*hidden/s)
  })

  it('marks the composer as processing while Nexus is generating', () => {
    const markup = renderPanel({
      streamingContent: 'Resposta em andamento',
      streamingMessageId: 'stream-1',
    })

    expect(markup).toContain('class="chat-composer input-focus input-focus--processing"')
  })

  it('renders a completed widget action with the green success icon instead of a text check', () => {
    const markup = renderPanel({
      chatHistory: [{
        role: 'model',
        type: 'widget',
        content: "Adicionando 'Beber agua'",
        widgetName: "Adicionando 'Beber agua'",
      }],
    })

    expect(markup).toContain('class="chat-done__check"')
    expect(markup).toContain('d="M20 6L9 17l-5-5"')
    expect(markup).toContain("<span>Adicionando &#x27;Beber agua&#x27;</span>")
    expect(markup).not.toContain("✓ Adicionando 'Beber agua'")
  })

  it('separates chat turns and keeps their typography compact', () => {
    const markup = renderPanel({
      chatHistory: [
        { role: 'user', content: 'Como está o sistema?' },
        { role: 'model', content: 'Tudo funcionando normalmente.' },
      ],
    })

    expect(markup).toContain('class="chat__thread chat__thread--history"')
    expect(chatStylesheet).toMatch(/\.chat__thread--history \{ padding-top: 76px; \}/)
    expect(chatStylesheet).not.toContain('font-size: calc(16px')
  })

  it('shows restored history at rest, without replaying the entry animation', () => {
    const markup = renderPanel({
      chatHistory: [
        { role: 'user', content: 'Como está o sistema?' },
        { role: 'model', content: 'Tudo funcionando normalmente.' },
      ],
    })

    expect(markup).not.toContain('chat-msg--enter')
    expect(markup).toContain('Tudo funcionando normalmente.')
  })

  it('opens a restored conversation with one caption and the changes as pills, without separator lines', () => {
    const markup = renderPanel({
      chatHistory: [
        {
          role: 'model',
          type: 'system',
          content: 'Conversa anterior: Layout limpo',
          timestamp: new Date(Date.now() - 60_000).toISOString(),
          sessionBoundary: true,
          recap: ['Layout limpo', 'Pomodoro adicionado'],
        },
        { role: 'user', content: 'Oi' },
        { role: 'model', content: 'Olá!' },
      ],
    })

    expect(markup.match(/Conversa anterior/g)).toHaveLength(1)
    expect(markup).toContain('há 1 min')
    expect(markup).toContain('<li>Layout limpo</li>')
    expect(markup).toContain('<li>Pomodoro adicionado</li>')
    expect(markup).not.toContain('Sessão anterior')
    expect(markup).not.toContain('chat-divider')
  })

  it.each(Object.keys(THEMES) as ThemeKey[])('keeps the user timestamp at 4.5:1 in %s', themeKey => {
    vi.stubGlobal('localStorage', {
      getItem: () => themeKey,
      setItem: vi.fn(),
    })
    const markup = renderPanel({
      chatHistory: [{ role: 'user', content: 'Olá', timestamp: '2026-09-01T12:00:00.000Z' }],
    })
    vi.unstubAllGlobals()

    // A hora aparece sem repetir o nome do perfil, em --nx-ink-2 (T.t2).
    expect(markup).toMatch(/<span class="chat-msg__time">\d{2}:\d{2}<\/span>/)
    expect(chatStylesheet).toMatch(/\.chat-msg__time \{[^}]*color: var\(--nx-ink-2\)/s)
    const background = parseHexColor(THEMES[themeKey].bg)
    expect(contrastRatio(composite(parseHexColor(THEMES[themeKey].t2), background), background)).toBeGreaterThanOrEqual(4.5)
  })

  it.each([
    ['dark-ios', '#2F72BA'],
    ['light-ios', '#2F72BA'],
    ['dark-mono', '#FFFFFF'],
    ['light-mono', '#000000'],
  ])('paints the user bubble %s with %s and the tail toward the composer', (themeKey, expectedBackground) => {
    vi.stubGlobal('localStorage', {
      getItem: () => themeKey,
      setItem: vi.fn(),
    })
    const markup = renderPanel({
      chatHistory: [{ role: 'user', content: 'Olá' }],
    })
    vi.unstubAllGlobals()

    expect(markup).toContain(`--chat-accent:${expectedBackground}`)
    expect(markup).toContain('class="chat-bubble"')
    expect(chatStylesheet).toMatch(/\.chat-bubble \{[^}]*border-radius: 20px 20px 6px 20px;[^}]*background: var\(--chat-accent\);[^}]*color: var\(--chat-accent-ink\)/s)
  })

  it.each(['dark-ios', 'light-ios'] as ThemeKey[])('keeps the user bubble text at 4.5:1 in %s', themeKey => {
    vi.stubGlobal('localStorage', {
      getItem: () => themeKey,
      setItem: vi.fn(),
    })
    const markup = renderPanel({
      chatHistory: [{ role: 'user', content: 'Olá' }],
    })
    vi.unstubAllGlobals()

    const accent = markup.match(/--chat-accent:(#[0-9A-Fa-f]{6})/)
    const ink = markup.match(/--chat-accent-ink:(#[0-9A-Fa-f]{6})/)
    expect(accent, 'chat accent exposed by ChatPanel').not.toBeNull()
    expect(ink, 'chat accent ink exposed by ChatPanel').not.toBeNull()

    expect(contrastRatio(parseHexColor(ink![1]), parseHexColor(accent![1]))).toBeGreaterThanOrEqual(4.5)
  })

  it.each([
    ['dark-ios', '#2F72BA'],
    ['light-ios', '#2F72BA'],
    ['dark-mono', '#FFFFFF'],
    ['light-mono', '#000000'],
  ])('paints the send button and input focus %s with %s when sendable', (themeKey, expectedBackground) => {
    vi.stubGlobal('localStorage', {
      getItem: () => themeKey,
      setItem: vi.fn(),
    })
    const markup = renderPanel({ promptInput: 'Olá' })
    vi.unstubAllGlobals()

    const button = markup.match(/<button[^>]*aria-label="Enviar mensagem"[^>]*>/)
    expect(button, 'send button rendered by ChatPanel').not.toBeNull()
    expect(button![0]).toContain('class="chat-send chat-send--ready"')
    expect(markup).toContain(`--chat-accent:${expectedBackground}`)
    expect(markup).toContain(`--nexus-input-accent:${expectedBackground}`)
    // Custom Nexus send glyph: rebalanced plane with the diamond node on the fold.
    expect(markup).toContain('M21 3.5 14 21l-3.6-8L3 9.7 21 3.5Z')
    expect(markup).toContain('M16.2 6.3l1.5 1.5-1.5 1.5-1.5-1.5Z')
  })
})

type Color = { r: number; g: number; b: number; a: number }

function parseHexColor(value: string): Color {
  const hex = value.slice(1)
  return {
    r: Number.parseInt(hex.slice(0, 2), 16),
    g: Number.parseInt(hex.slice(2, 4), 16),
    b: Number.parseInt(hex.slice(4, 6), 16),
    a: hex.length === 8 ? Number.parseInt(hex.slice(6, 8), 16) / 255 : 1,
  }
}

function composite(foreground: Color, background: Color): Color {
  const alpha = foreground.a + background.a * (1 - foreground.a)
  return {
    r: (foreground.r * foreground.a + background.r * background.a * (1 - foreground.a)) / alpha,
    g: (foreground.g * foreground.a + background.g * background.a * (1 - foreground.a)) / alpha,
    b: (foreground.b * foreground.a + background.b * background.a * (1 - foreground.a)) / alpha,
    a: alpha,
  }
}

function luminance(color: Color): number {
  const linear = (channel: number) => {
    const normalized = channel / 255
    return normalized <= 0.04045 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * linear(color.r) + 0.7152 * linear(color.g) + 0.0722 * linear(color.b)
}

function contrastRatio(foreground: Color, background: Color): number {
  const [lighter, darker] = [luminance(foreground), luminance(background)].sort((a, b) => b - a)
  return (lighter + 0.05) / (darker + 0.05)
}
