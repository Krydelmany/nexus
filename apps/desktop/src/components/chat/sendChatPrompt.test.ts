import { describe, expect, it, vi } from 'vitest'
import { sendChatPrompt } from './sendChatPrompt'

describe('chat submission guard', () => {
  it.each([
    { connected: false, isGenerating: false, hasPendingAction: false, text: 'Pomodoro' },
    { connected: true, isGenerating: true, hasPendingAction: false, text: 'Pomodoro' },
    { connected: true, isGenerating: false, hasPendingAction: true, text: 'Pomodoro' },
    { connected: true, isGenerating: false, hasPendingAction: false, text: '   ' },
  ])('does not dispatch an unavailable request: %j', ({ text, ...state }) => {
    const send = vi.fn()
    sendChatPrompt(text, state, send)
    expect(send).not.toHaveBeenCalled()
  })

  it('dispatches the entered request exactly once while ready', () => {
    const send = vi.fn()
    sendChatPrompt('Um pomodoro para meus estudos', { connected: true, isGenerating: false, hasPendingAction: false }, send)
    expect(send).toHaveBeenCalledOnce()
    expect(send).toHaveBeenCalledWith('Um pomodoro para meus estudos')
  })
})
