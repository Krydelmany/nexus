import { describe, expect, it, vi } from 'vitest'
import { triggerQuickActionIfAvailable } from './quickActionAvailability'

describe('quick action availability', () => {
  it.each([
    { connected: false, isGenerating: false },
    { connected: true, isGenerating: true },
  ])('closes an open menu and does not act when unavailable: %j', availability => {
    const closeMenu = vi.fn()
    const action = vi.fn()
    triggerQuickActionIfAvailable(availability, closeMenu, action)
    expect(closeMenu).toHaveBeenCalledOnce()
    expect(action).not.toHaveBeenCalled()
  })

  it('closes the menu and acts once when available', () => {
    const closeMenu = vi.fn()
    const action = vi.fn()
    triggerQuickActionIfAvailable({ connected: true, isGenerating: false }, closeMenu, action)
    expect(closeMenu).toHaveBeenCalledOnce()
    expect(action).toHaveBeenCalledOnce()
  })
})
