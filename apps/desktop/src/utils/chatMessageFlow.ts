import type { ChatMessage } from '../types/desktop'

export type DisplayChatMessage = ChatMessage & { isStreaming?: boolean }

export function buildDisplayMessages(
  history: ChatMessage[],
  streamingContent: string | null,
  streamingMessageId: string | null,
): DisplayChatMessage[] {
  if (!streamingContent || !streamingMessageId) return history
  return [
    ...history,
    { id: streamingMessageId, role: 'model', content: streamingContent, isStreaming: true },
  ]
}
