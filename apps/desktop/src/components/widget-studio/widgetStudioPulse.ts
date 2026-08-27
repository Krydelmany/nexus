export interface ConfirmationPulseController {
  confirm: (widgetId: string) => void
  dispose: () => void
}

export function createConfirmationPulseController<FrameHandle, TimerHandle>({
  requestFrame,
  cancelFrame,
  setTimer,
  clearTimer,
  onValue,
}: {
  requestFrame: (callback: () => void) => FrameHandle
  cancelFrame: (handle: FrameHandle) => void
  setTimer: (callback: () => void, delay: number) => TimerHandle
  clearTimer: (handle: TimerHandle) => void
  onValue: (widgetId: string | null) => void
}): ConfirmationPulseController {
  let active = true
  let frame: FrameHandle | null = null
  let timer: TimerHandle | null = null

  const cancelPending = () => {
    if (frame !== null) cancelFrame(frame)
    if (timer !== null) clearTimer(timer)
    frame = null
    timer = null
  }

  return {
    confirm(widgetId) {
      if (!active) return
      cancelPending()
      onValue(null)
      frame = requestFrame(() => {
        frame = null
        if (!active) return
        onValue(widgetId)
        timer = setTimer(() => {
          timer = null
          if (active) onValue(null)
        }, 360)
      })
    },
    dispose() {
      if (!active) return
      active = false
      cancelPending()
    },
  }
}
