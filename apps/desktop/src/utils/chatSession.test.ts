import { describe, expect, it } from 'vitest'
import type { ChatMessage } from '../types/desktop'
import {
  formatChatMessageTime,
  formatSessionAge,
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

  it('keeps the Nexus record that the model reads next turn', () => {
    const turn: ChatMessage[] = [
      { role: 'user', content: 'skin do Cara de Barro no media player' },
      {
        role: 'model',
        content: 'Apliquei o tema do Cara de Barro.',
        modelContent: 'Apliquei o tema do Cara de Barro.\n\n[Registro do Nexus — feito neste turno: Skin aplicado]',
      },
    ]

    expect(prepareStoredMessages(turn, 25)[1].modelContent).toContain('Registro do Nexus')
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

describe('formatSessionAge', () => {
  const now = new Date('2026-10-16T12:00:00Z')

  it('describes how long ago the restored conversation happened', () => {
    expect(formatSessionAge('2026-10-16T11:59:40Z', now)).toBe('agora há pouco')
    expect(formatSessionAge('2026-10-16T11:55:00Z', now)).toBe('há 5 min')
    expect(formatSessionAge('2026-10-16T09:00:00Z', now)).toBe('há 3 h')
    expect(formatSessionAge('2026-10-15T09:00:00Z', now)).toBe('ontem')
    expect(formatSessionAge('2026-10-12T09:00:00Z', now)).toBe('há 4 dias')
  })

  it('returns null without a valid timestamp', () => {
    expect(formatSessionAge(undefined, now)).toBeNull()
    expect(formatSessionAge('not a date', now)).toBeNull()
  })
})
