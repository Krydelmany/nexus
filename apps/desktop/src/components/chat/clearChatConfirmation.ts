export const CLEAR_CHAT_CONFIRMATION_DURATION_MS = 3_000

export function scheduleClearChatConfirmationExpiry(onExpire: () => void) {
  return setTimeout(onExpire, CLEAR_CHAT_CONFIRMATION_DURATION_MS)
}
