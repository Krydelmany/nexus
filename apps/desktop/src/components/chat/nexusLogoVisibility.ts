import type { ChatMessage } from '../../types/desktop'

export function getLatestNexusLogoMessageIndex(messages: ChatMessage[]): number {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (messages[index].role !== 'user') continue

    for (let responseIndex = index + 1; responseIndex < messages.length; responseIndex += 1) {
      if (messages[responseIndex].role === 'model') return responseIndex
    }

    return -1
  }

  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (messages[index].role === 'model') return index
  }

  return -1
}
