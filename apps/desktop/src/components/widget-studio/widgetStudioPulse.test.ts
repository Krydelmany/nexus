import { expect, it, vi } from 'vitest'
import { createConfirmationPulseController } from './widgetStudioPulse'

it('cancels superseded frame and timer handles and cancels pending work on dispose', () => {
  const frames = new Map<number, () => void>()
  const timers = new Map<number, () => void>()
  let nextFrame = 1
  let nextTimer = 101
  const cancelFrame = vi.fn((handle: number) => { frames.delete(handle) })
  const clearTimer = vi.fn((handle: number) => { timers.delete(handle) })
  const onValue = vi.fn()
  const controller = createConfirmationPulseController<number, number>({
    requestFrame: callback => {
      const handle = nextFrame++
      frames.set(handle, callback)
      return handle
    },
    cancelFrame,
    setTimer: (callback, delay) => {
      expect(delay).toBe(360)
      const handle = nextTimer++
      timers.set(handle, callback)
      return handle
    },
    clearTimer,
    onValue,
  })

  controller.confirm('widget-a')
  controller.confirm('widget-b')
  expect(cancelFrame).toHaveBeenCalledWith(1)

  frames.get(2)?.()
  expect(onValue).toHaveBeenLastCalledWith('widget-b')
  expect(timers.has(101)).toBe(true)

  controller.confirm('widget-c')
  expect(clearTimer).toHaveBeenCalledWith(101)
  controller.dispose()
  expect(cancelFrame).toHaveBeenCalledWith(3)

  const writesBeforeLateCallbacks = onValue.mock.calls.length
  timers.get(101)?.()
  frames.get(3)?.()
  expect(onValue).toHaveBeenCalledTimes(writesBeforeLateCallbacks)
})

it('cancels an active pulse timer on dispose', () => {
  let frameCallback: (() => void) | null = null
  const clearTimer = vi.fn()
  const onValue = vi.fn()
  const controller = createConfirmationPulseController<number, number>({
    requestFrame: callback => {
      frameCallback = callback
      return 1
    },
    cancelFrame: vi.fn(),
    setTimer: () => 22,
    clearTimer,
    onValue,
  })

  controller.confirm('widget-a')
  expect(frameCallback).not.toBeNull()
  ;(frameCallback as (() => void) | null)?.()
  controller.dispose()

  expect(clearTimer).toHaveBeenCalledOnce()
  expect(clearTimer).toHaveBeenCalledWith(22)
})
