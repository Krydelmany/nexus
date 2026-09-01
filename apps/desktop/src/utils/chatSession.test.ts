import { describe, expect, it } from 'vitest'
import type { ChatMessage } from '../types/desktop'
import {
  formatChatMessageTime,
  keepCompletedTurns,
  prepareStoredMessages,
} from './chatSession'

describe('chat session history', () => {
  const completedTurn: ChatMessage[] = [
    { role: 'user', content: 'Crie um monitor', timestamp: '2026-07-22T14:01:00.000Z' },
    {
      role: 'model',
      content: 'Monitor criado',
      type: 'widget',
      widgetName: 'System Monitor',
      timestamp: '2026-07-22T14:01:10.000Z',
      layoutUpdate: { version: '1.0', layout: { columns: 4, widgets: [] } },
      gridPreview: { columns: 4, widgets: [], highlightGreen: [], highlightRed: [] },
    },
  ]

  it('preserves a compact widget completion in storage', () => {
    const stored = prepareStoredMessages(completedTurn, 25)

    expect(stored).toEqual([
      completedTurn[0],
      {
        role: 'model',
        content: 'Monitor criado',
        type: 'widget',
        widgetName: 'System Monitor',
        timestamp: '2026-07-22T14:01:10.000Z',
      },
    ])
  })

  it('drops a trailing user message without an assistant completion', () => {
    const broken = [...completedTurn, { role: 'user' as const, content: 'Pergunta nova' }]

    expect(keepCompletedTurns(broken)).toEqual(completedTurn)
  })

  it('persists operational warnings without turning them into model text', () => {
    const messages: ChatMessage[] = [
      ...completedTurn,
      {
        role: 'model',
        content: 'O controle de mídia não está disponível neste backend.',
        variant: 'warning',
        includeInModel: false,
      },
    ]

    const stored = prepareStoredMessages(messages, 25)

    expect(stored.at(-1)).toMatchObject({
      content: 'O controle de mídia não está disponível neste backend.',
      includeInModel: false,
    })
  })

  it('formats the timestamp stored on the message instead of the current time', () => {
    expect(formatChatMessageTime('2026-07-22T14:01:00.000Z', 'pt-BR', 'UTC')).toBe('14:01')
    expect(formatChatMessageTime(undefined, 'pt-BR', 'UTC')).toBeNull()
  })
})
