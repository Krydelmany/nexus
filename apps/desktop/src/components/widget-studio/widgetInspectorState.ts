import type { QuickActionResult } from '../../types/desktop'
import type { SkinSaveFeedbackKind } from '../../utils/skinSaveState'
import type { SkinSaveResponse } from './widgetStudioApi'
import type { StoredSkinMeta } from './widgetStudioState'

export type InspectorOperation = {
  phase: 'idle' | 'pending' | 'success' | 'error'
  message: string | null
}

export function scheduleRemoveConfirmation(onExpire: () => void) {
  return setTimeout(onExpire, 3_000)
}

export interface InstanceGuard {
  activate: () => void
  capture: () => () => boolean
  invalidate: () => void
}

export function createInstanceGuard(): InstanceGuard {
  let active = true
  let generation = 0

  return {
    activate() {
      active = true
    },
    capture() {
      const capturedGeneration = generation
      return () => active && generation === capturedGeneration
    },
    invalidate() {
      active = false
      generation += 1
    },
  }
}

export async function runQuickActionMutation({
  widgetId,
  request,
  successMessage,
  fallbackMessage,
  onConfirmed,
}: {
  widgetId: string
  request: () => Promise<QuickActionResult>
  successMessage: string
  fallbackMessage: string
  onConfirmed: (widgetId: string) => void
}): Promise<InspectorOperation> {
  try {
    const result = await request()
    if (result.status !== 'success') {
      return { phase: 'error', message: result.message ?? fallbackMessage }
    }
    onConfirmed(widgetId)
    return { phase: 'success', message: successMessage }
  } catch (error) {
    return {
      phase: 'error',
      message: error instanceof Error ? error.message : fallbackMessage,
    }
  }
}

export async function runGuardedQuickActionMutation({
  isCurrent,
  onOperation,
  ...mutation
}: Parameters<typeof runQuickActionMutation>[0] & {
  isCurrent: () => boolean
  onOperation: (operation: InspectorOperation) => void
}): Promise<InspectorOperation> {
  const operation = await runQuickActionMutation(mutation)
  if (isCurrent()) onOperation(operation)
  return operation
}

export async function runRestoreMutation({
  widgetId,
  request,
  successMessage,
  fallbackMessage,
  isCurrent,
  onOperation,
  onConfirmed,
}: {
  widgetId: string
  request: () => Promise<unknown>
  successMessage: string
  fallbackMessage: string
  isCurrent: () => boolean
  onOperation: (operation: InspectorOperation) => void
  onConfirmed: (widgetId: string) => void
}): Promise<void> {
  try {
    await request()
  } catch (error) {
    if (isCurrent()) {
      onOperation({
        phase: 'error',
        message: error instanceof Error ? error.message : fallbackMessage,
      })
    }
    return
  }

  if (isCurrent()) onOperation({ phase: 'success', message: successMessage })
  onConfirmed(widgetId)
}

export async function runSaveMutation({
  request,
  fallbackMessage,
  isCurrent,
  onAdoptSkin,
  onLibraryChanged,
  onOperation,
  onFeedbackKind,
  onSavingChange,
}: {
  request: () => Promise<SkinSaveResponse>
  fallbackMessage: string
  isCurrent: () => boolean
  onAdoptSkin: (skin: StoredSkinMeta) => void
  onLibraryChanged: () => void
  onOperation: (operation: InspectorOperation) => void
  onFeedbackKind: (kind: SkinSaveFeedbackKind) => void
  onSavingChange: (saving: boolean) => void
}): Promise<void> {
  let response: SkinSaveResponse
  try {
    response = await request()
  } catch (error) {
    if (isCurrent()) {
      onFeedbackKind('error')
      onOperation({
        phase: 'error',
        message: error instanceof Error ? error.message : fallbackMessage,
      })
      onSavingChange(false)
    }
    return
  }

  if (isCurrent()) {
    onAdoptSkin(response.skin)
    onOperation({ phase: 'success', message: response.message })
    onFeedbackKind(response.status === 'duplicate' ? 'info' : 'success')
    onSavingChange(false)
  }
  onLibraryChanged()
}

export interface RemoveConfirmationFlow {
  click: (runRemoval: () => Promise<unknown>) => Promise<void>
  dispose: () => void
}

export function createRemoveConfirmationFlow<Handle>({
  schedule,
  cancel,
  onConfirmChange,
}: {
  schedule: (onExpire: () => void) => Handle
  cancel: (handle: Handle) => void
  onConfirmChange: (confirming: boolean) => void
}): RemoveConfirmationFlow {
  let confirming = false
  let pending = false
  let disposed = false
  let handle: Handle | null = null

  return {
    async click(runRemoval) {
      if (disposed || pending) return
      if (!confirming) {
        confirming = true
        onConfirmChange(true)
        handle = schedule(() => {
          handle = null
          if (disposed || !confirming) return
          confirming = false
          onConfirmChange(false)
        })
        return
      }

      confirming = false
      if (handle !== null) cancel(handle)
      handle = null
      onConfirmChange(false)
      pending = true
      try {
        await runRemoval()
      } finally {
        pending = false
      }
    },
    dispose() {
      disposed = true
      confirming = false
      if (handle !== null) cancel(handle)
      handle = null
    },
  }
}
