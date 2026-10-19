import type { ChatMessage } from '../types/desktop'

export function keepCompletedTurns(messages: ChatMessage[]): ChatMessage[] {
  const conversational = messages.filter(message => (
    !message.isError
    && !message.pendingId
    && message.type !== 'system'
  ))
  let lastModelIndex = -1
  for (let index = conversational.length - 1; index >= 0; index -= 1) {
    if (conversational[index].role === 'model') {
      lastModelIndex = index
      break
    }
  }
  return lastModelIndex >= 0 ? conversational.slice(0, lastModelIndex + 1) : []
}

export function prepareStoredMessages(messages: ChatMessage[], limit: number): ChatMessage[] {
  return keepCompletedTurns(messages)
    .slice(-limit)
    .map(message => {
      const compact: ChatMessage = {
        role: message.role,
        content: message.content,
      }
      if (message.modelContent) compact.modelContent = message.modelContent
      if (message.id) compact.id = message.id
      if (message.timestamp) compact.timestamp = message.timestamp
      if (message.includeInModel === false) compact.includeInModel = false
      if (message.type) compact.type = message.type
      if (message.widgetName) compact.widgetName = message.widgetName
      if (message.variant) compact.variant = message.variant
      return compact
    })
}

export function formatChatMessageTime(
  timestamp: string | undefined,
  locale?: string,
  timeZone?: string,
): string | null {
  if (!timestamp) return null
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return null
  return new Intl.DateTimeFormat(locale, {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    ...(timeZone ? { timeZone } : {}),
  }).format(date)
}

/** "há 5 min", "há 2 h", "ontem", "há 3 dias" — idade de uma conversa restaurada. */
export function formatSessionAge(timestamp: string | undefined, now: Date = new Date()): string | null {
  if (!timestamp) return null
  const then = new Date(timestamp)
  if (Number.isNaN(then.getTime())) return null
  const minutes = Math.max(0, Math.floor((now.getTime() - then.getTime()) / 60_000))
  if (minutes < 1) return 'agora há pouco'
  if (minutes < 60) return `há ${minutes} min`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `há ${hours} h`
  const days = Math.floor(hours / 24)
  return days === 1 ? 'ontem' : `há ${days} dias`
}
