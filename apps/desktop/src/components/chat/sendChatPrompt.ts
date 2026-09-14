export type ChatAvailability = {
  connected: boolean
  isGenerating: boolean
  hasPendingAction: boolean
}

export function canSendChatPrompt(text: string, availability: ChatAvailability) {
  return availability.connected
    && !availability.isGenerating
    && !availability.hasPendingAction
    && Boolean(text.trim())
}

export function sendChatPrompt(text: string, availability: ChatAvailability, onSendPrompt: (text: string) => void) {
  if (!canSendChatPrompt(text, availability)) return
  onSendPrompt(text)
}
