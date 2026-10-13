import { createElement, createRef } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { ChatMessage } from '../../types/desktop'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { THEMES, type ThemeKey } from '../../themes'
import { buildDisplayMessages } from '../../utils/chatMessageFlow'
import { ChatPanel } from './ChatPanel'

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

  it('keeps the sticky chat composer opaque with a gentle fade', () => {
    const markup = renderPanel({})

    expect(markup).toContain('background:#1C1C1E')
    expect(markup).toContain('rgba(0,0,0,0.65) 30%')
  })

  it('lets dropdown overlays escape the chat composer', () => {
    const markup = renderPanel({})

    expect(markup).toContain('class="input-focus" style="display:flex;gap:8px;overflow:visible')
  })

  it('marks the composer as processing while Nexus is generating', () => {
    const markup = renderPanel({
      streamingContent: 'Resposta em andamento',
      streamingMessageId: 'stream-1',
    })

    expect(markup).toContain('class="input-focus input-focus--processing"')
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

    expect(markup).toContain('d="M20 6L9 17l-5-5"')
    expect(markup).toContain('opacity:0.6')
    expect(markup).toContain("Adicionando &#x27;Beber agua&#x27;</div>")
    expect(markup).not.toContain("✓ Adicionando 'Beber agua'")
  })

  it('separates chat turns and keeps their typography compact', () => {
    const markup = renderPanel({
      chatHistory: [
        { role: 'user', content: 'Como está o sistema?' },
        { role: 'model', content: 'Tudo funcionando normalmente.' },
      ],
    })

    expect(markup).toContain('padding:76px 24px 32px;display:flex;flex-direction:column;gap:20px')
    expect(markup).not.toContain('font-size:calc(16px * var(--ui-scale, 1))')
  })

  it('shows restored history at rest, without replaying the entry animation', () => {
    const markup = renderPanel({
      chatHistory: [
        { role: 'user', content: 'Como está o sistema?' },
        { role: 'model', content: 'Tudo funcionando normalmente.' },
      ],
    })

    expect(markup).not.toContain('msgInSpring')
    expect(markup).toContain('Tudo funcionando normalmente.')
  })

  it.each(Object.keys(THEMES) as ThemeKey[])('keeps the rendered user timestamp at 4.5:1 in %s', themeKey => {
    vi.stubGlobal('localStorage', {
      getItem: () => themeKey,
      setItem: vi.fn(),
    })
    const markup = renderPanel({
      chatHistory: [{ role: 'user', content: 'Olá', timestamp: '2026-09-01T12:00:00.000Z' }],
    })
    vi.unstubAllGlobals()

    const tag = markup.match(/<span style="([^"]*font-size:calc\(11px \* var\(--ui-scale, 1\)\)[^"]*)">\d{2}:\d{2}<\/span>/)
    expect(tag, 'timestamp rendered by ChatPanel').not.toBeNull()
    const declarations = Object.fromEntries(tag![1].split(';').filter(Boolean).map(entry => entry.split(':', 2)))
    const foreground = parseHexColor(declarations.color)
    foreground.a *= Number(declarations.opacity ?? 1)
    const background = parseHexColor(THEMES[themeKey].bg)

    expect(contrastRatio(composite(foreground, background), background)).toBeGreaterThanOrEqual(4.5)
  })

  it.each([
    ['dark-ios', '#2F72BA'],
    ['light-ios', '#2F72BA'],
    ['dark-mono', '#FFFFFF'],
    ['light-mono', '#000000'],
  ])('paints the user bubble %s with %s and the tail on top', (themeKey, expectedBackground) => {
    vi.stubGlobal('localStorage', {
      getItem: () => themeKey,
      setItem: vi.fn(),
    })
    const markup = renderPanel({
      chatHistory: [{ role: 'user', content: 'Olá' }],
    })
    vi.unstubAllGlobals()

    expect(markup).toContain(`background:${expectedBackground}`)
    expect(markup).toContain('border-radius:18px 4px 18px 18px')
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

    const bubble = markup.match(/<div style="([^"]*padding:11px 15px[^"]*)">/)
    expect(bubble, 'user bubble rendered by ChatPanel').not.toBeNull()
    const declarations = Object.fromEntries(bubble![1].split(';').filter(Boolean).map(entry => entry.split(':', 2)))

    expect(contrastRatio(parseHexColor(declarations.color), parseHexColor(declarations.background))).toBeGreaterThanOrEqual(4.5)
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
    expect(button![0]).toContain(`background:${expectedBackground}`)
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
