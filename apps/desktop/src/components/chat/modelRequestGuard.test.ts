import { afterEach, describe, expect, it, vi } from 'vitest'
import { changeChatModel, MODEL_CATALOGUE_TIMEOUT_MS, type ChatModel } from './chatModelApi'
import { cancelLatestRequest, executeLatestModelSwitch, isLatestRequestActive, startLatestRequest, type RequestSlot } from './modelRequestGuard'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('model switch request lifecycle', () => {
  it('aborts and invalidates a pending switch when connection is lost', async () => {
    const slot: RequestSlot = { current: null }
    const controller = startLatestRequest(slot)
    let resolve!: (model: { id: string; label: string }) => void
    const response = new Promise<{ id: string; label: string }>(done => { resolve = done })
    let applied: { id: string; label: string } | null = null
    const completion = response.then(model => {
      if (isLatestRequestActive(slot, controller, false)) applied = model
    })

    cancelLatestRequest(slot)
    resolve({ id: 'pro', label: 'Pro' })
    await completion

    expect(controller.signal.aborted).toBe(true)
    expect(slot.current).toBeNull()
    expect(applied).toBeNull()
  })

  it('releases switching and preserves the current model when a POST times out', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => undefined)))
    const slot: RequestSlot = { current: null }
    let current: ChatModel = { id: 'fast', label: 'Flash' }
    let switching = false
    let visibleError: unknown

    const request = executeLatestModelSwitch({
      slot,
      isConnected: () => true,
      request: signal => changeChatModel('pro', signal),
      onConfirmed: model => { current = model },
      onError: error => { visibleError = error },
      onSwitchingChange: value => { switching = value },
    })

    expect(switching).toBe(true)
    await vi.advanceTimersByTimeAsync(MODEL_CATALOGUE_TIMEOUT_MS)
    await request

    expect(current).toEqual({ id: 'fast', label: 'Flash' })
    expect(switching).toBe(false)
    expect(visibleError).toBeInstanceOf(Error)
    expect((visibleError as Error).message).toContain('tempo')
  })
})
