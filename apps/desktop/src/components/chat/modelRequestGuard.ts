export type RequestSlot = { current: AbortController | null }
export function startLatestRequest(slot: RequestSlot) {
  slot.current?.abort()
  const controller = new AbortController()
  slot.current = controller
  return controller
}
export function cancelLatestRequest(slot: RequestSlot) {
  slot.current?.abort()
  slot.current = null
}
export function isLatestRequestActive(slot: RequestSlot, controller: AbortController, connected: boolean) {
  return connected && slot.current === controller && !controller.signal.aborted
}
export function releaseLatestRequest(slot: RequestSlot, controller: AbortController) {
  if (slot.current !== controller) return false
  slot.current = null
  return true
}

type LatestModelSwitchOptions<T> = {
  slot: RequestSlot
  isConnected: () => boolean
  request: (signal: AbortSignal) => Promise<T>
  onConfirmed: (value: T) => void
  onError: (error: unknown) => void
  onSwitchingChange: (switching: boolean) => void
}

export async function executeLatestModelSwitch<T>({
  slot,
  isConnected,
  request,
  onConfirmed,
  onError,
  onSwitchingChange,
}: LatestModelSwitchOptions<T>): Promise<void> {
  const controller = startLatestRequest(slot)
  onSwitchingChange(true)
  try {
    const confirmed = await request(controller.signal)
    if (!isLatestRequestActive(slot, controller, isConnected())) return
    onConfirmed(confirmed)
  } catch (error) {
    if (!isLatestRequestActive(slot, controller, isConnected())) return
    onError(error)
  } finally {
    if (releaseLatestRequest(slot, controller)) onSwitchingChange(false)
  }
}
