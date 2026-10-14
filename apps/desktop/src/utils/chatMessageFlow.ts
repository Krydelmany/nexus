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

// Identidade estável de uma mensagem para decidir se ela já entrou na tela.
// Mensagens de streaming e respostas finais compartilham o mesmo `id`, então o
// handoff de streaming → final não é tratado como uma mensagem nova.
export function messageIdentity(message: DisplayChatMessage): string {
  if (message.id) return message.id
  return `${message.role}|${message.type ?? ''}|${message.timestamp ?? ''}|${message.content}`
}

// Seleciona quais mensagens devem tocar a animação de entrada. Somente mensagens
// inéditas depois do primeiro commit animam; o histórico restaurado ou um
// remount (troca de tela/tema) aparece em repouso, sem replay — como ChatGPT/Claude.
export function selectEnteringMessageIdentities(
  identities: readonly string[],
  seen: ReadonlySet<string>,
  hasEnteredOnce: boolean,
): { entering: Set<string>; seen: Set<string> } {
  const entering = new Set<string>()
  const nextSeen = new Set(seen)
  for (const identity of identities) {
    if (nextSeen.has(identity)) continue
    nextSeen.add(identity)
    if (hasEnteredOnce) entering.add(identity)
  }
  return { entering, seen: nextSeen }
}
