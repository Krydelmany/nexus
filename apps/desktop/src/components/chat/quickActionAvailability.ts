export type QuickActionAvailability = { connected: boolean; isGenerating: boolean }
export function quickActionsAvailable(availability: QuickActionAvailability) {
  return availability.connected && !availability.isGenerating
}

export function triggerQuickActionIfAvailable(
  availability: QuickActionAvailability,
  closeMenu: () => void,
  action: () => void,
) {
  closeMenu()
  if (!quickActionsAvailable(availability)) return
  action()
}
