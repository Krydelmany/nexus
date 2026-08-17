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
})
