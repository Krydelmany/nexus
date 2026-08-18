import { afterEach, describe, expect, it, vi } from 'vitest'
import { CLEAR_CHAT_CONFIRMATION_DURATION_MS, scheduleClearChatConfirmationExpiry } from './clearChatConfirmation'

describe('scheduleClearChatConfirmationExpiry', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('expires the confirmation after three seconds', () => {
    vi.useFakeTimers()
    const expireConfirmation = vi.fn()

    scheduleClearChatConfirmationExpiry(expireConfirmation)

    vi.advanceTimersByTime(CLEAR_CHAT_CONFIRMATION_DURATION_MS - 1)
    expect(expireConfirmation).not.toHaveBeenCalled()

    vi.advanceTimersByTime(1)
    expect(expireConfirmation).toHaveBeenCalledOnce()
  })
})
