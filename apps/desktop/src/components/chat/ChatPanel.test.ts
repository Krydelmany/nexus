import { createElement, createRef } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { ChatMessage } from '../../types/desktop'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { buildDisplayMessages } from '../../utils/chatMessageFlow'
import { ChatPanel } from './ChatPanel'

function renderPanel({
  chatHistory = [],
  streamingContent = null,
  streamingMessageId = null,
}: {
  chatHistory?: ChatMessage[]
  streamingContent?: string | null
  streamingMessageId?: string | null
}): string {
  return renderToStaticMarkup(
    createElement(
      ThemeProvider,
      null,
      createElement(ChatPanel, {
        connected: true,
        chatHistory,
        isGenerating: streamingContent !== null,
        promptInput: '',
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
    expect(markup).toContain('font-size:calc(13px * var(--ui-scale, 1));color:#EBEBF599">Adicionando')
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
})
