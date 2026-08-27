import { describe, expect, it, vi } from 'vitest'
import type { StoredSkinMeta } from './widgetStudioState'
import {
  createInstanceGuard,
  createRemoveConfirmationFlow,
  runGuardedQuickActionMutation,
  runQuickActionMutation,
  runRestoreMutation,
  runSaveMutation,
} from './widgetInspectorState'

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: Error) => void
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise
    reject = rejectPromise
  })
  return { promise, resolve, reject }
}

describe('quick-action mutation honesty', () => {
  it.each([
    ['structured error', async () => ({ status: 'error' as const, message: 'Rejeitado.' })],
    ['rejected promise', async () => { throw new Error('Offline.') }],
  ])('%s never confirms', async (_case, request) => {
    const onConfirmed = vi.fn()

    const operation = await runQuickActionMutation({
      widgetId: 'timer-1',
      request,
      successMessage: 'Atualizado.',
      fallbackMessage: 'Falhou.',
      onConfirmed,
    })

    expect(operation.phase).toBe('error')
    expect(onConfirmed).not.toHaveBeenCalled()
  })

  it('does not commit a completion after its instance generation is invalidated', async () => {
    const pending = deferred<{ status: 'success' }>()
    const guard = createInstanceGuard()
    const isCurrent = guard.capture()
    const onOperation = vi.fn()
    const onConfirmed = vi.fn()

    const completion = runGuardedQuickActionMutation({
      widgetId: 'timer-1',
      request: () => pending.promise,
      successMessage: 'Atualizado.',
      fallbackMessage: 'Falhou.',
      onConfirmed,
      isCurrent,
      onOperation,
    })
    guard.invalidate()
    pending.resolve({ status: 'success' })
    await completion

    expect(onOperation).not.toHaveBeenCalled()
    expect(onConfirmed).toHaveBeenCalledOnce()
  })
})

describe('restore mutation', () => {
  it('confirms exactly once after success', async () => {
    const onOperation = vi.fn()
    const onConfirmed = vi.fn()

    await runRestoreMutation({
      widgetId: 'system-1',
      request: async () => undefined,
      successMessage: 'Aparência nativa restaurada.',
      fallbackMessage: 'Falhou.',
      isCurrent: () => true,
      onOperation,
      onConfirmed,
    })

    expect(onConfirmed).toHaveBeenCalledOnce()
    expect(onConfirmed).toHaveBeenCalledWith('system-1')
    expect(onOperation).toHaveBeenCalledWith({
      phase: 'success',
      message: 'Aparência nativa restaurada.',
    })
  })

  it('does not confirm a rejected request', async () => {
    const onOperation = vi.fn()
    const onConfirmed = vi.fn()

    await runRestoreMutation({
      widgetId: 'system-1',
      request: async () => { throw new Error('Restore recusado.') },
      successMessage: 'Aparência nativa restaurada.',
      fallbackMessage: 'Falhou.',
      isCurrent: () => true,
      onOperation,
      onConfirmed,
    })

    expect(onConfirmed).not.toHaveBeenCalled()
    expect(onOperation).toHaveBeenCalledWith({ phase: 'error', message: 'Restore recusado.' })
  })
})

describe('save mutation', () => {
  const returnedSkin: StoredSkinMeta = {
    id: 'skin-returned',
    name: 'Neon',
    widget_type: 'system_monitor',
    created_at: '2026-08-27T00:00:00Z',
  }

  it.each(['ok', 'duplicate'] as const)('%s adopts the returned skin and invalidates once', async status => {
    const onAdoptSkin = vi.fn()
    const onLibraryChanged = vi.fn()
    const onOperation = vi.fn()
    const onFeedbackKind = vi.fn()
    const onSavingChange = vi.fn()

    await runSaveMutation({
      request: async () => ({ status, skin: returnedSkin, message: 'Persistida.' }),
      fallbackMessage: 'Falhou.',
      isCurrent: () => true,
      onAdoptSkin,
      onLibraryChanged,
      onOperation,
      onFeedbackKind,
      onSavingChange,
    })

    expect(onAdoptSkin).toHaveBeenCalledOnce()
    expect(onAdoptSkin).toHaveBeenCalledWith(returnedSkin)
    expect(onLibraryChanged).toHaveBeenCalledOnce()
    expect(onOperation).toHaveBeenCalledWith({ phase: 'success', message: 'Persistida.' })
    expect(onFeedbackKind).toHaveBeenCalledWith(status === 'duplicate' ? 'info' : 'success')
    expect(onSavingChange).toHaveBeenCalledWith(false)
  })

  it('does not adopt or invalidate after failure', async () => {
    const onAdoptSkin = vi.fn()
    const onLibraryChanged = vi.fn()
    const onOperation = vi.fn()

    await runSaveMutation({
      request: async () => { throw new Error('Save recusado.') },
      fallbackMessage: 'Falhou.',
      isCurrent: () => true,
      onAdoptSkin,
      onLibraryChanged,
      onOperation,
      onFeedbackKind: vi.fn(),
      onSavingChange: vi.fn(),
    })

    expect(onAdoptSkin).not.toHaveBeenCalled()
    expect(onLibraryChanged).not.toHaveBeenCalled()
    expect(onOperation).toHaveBeenCalledWith({ phase: 'error', message: 'Save recusado.' })
  })

  it('keeps a stale successful completion out of inspector-local state', async () => {
    const pending = deferred<{ status: 'ok'; skin: StoredSkinMeta; message: string }>()
    const guard = createInstanceGuard()
    const isCurrent = guard.capture()
    const onAdoptSkin = vi.fn()
    const onOperation = vi.fn()
    const onFeedbackKind = vi.fn()
    const onSavingChange = vi.fn()
    const onLibraryChanged = vi.fn()

    const completion = runSaveMutation({
      request: () => pending.promise,
      fallbackMessage: 'Falhou.',
      isCurrent,
      onAdoptSkin,
      onLibraryChanged,
      onOperation,
      onFeedbackKind,
      onSavingChange,
    })
    guard.invalidate()
    pending.resolve({ status: 'ok', skin: returnedSkin, message: 'Persistida.' })
    await completion

    expect(onAdoptSkin).not.toHaveBeenCalled()
    expect(onOperation).not.toHaveBeenCalled()
    expect(onFeedbackKind).not.toHaveBeenCalled()
    expect(onSavingChange).not.toHaveBeenCalled()
    expect(onLibraryChanged).toHaveBeenCalledOnce()
  })
})

describe('remove confirmation flow', () => {
  it('arms first and runs exactly one request and confirmation on the second click', async () => {
    let expiry: (() => void) | null = null
    const onConfirmChange = vi.fn()
    const requestPending = deferred<{ status: 'success' }>()
    const request = vi.fn(() => requestPending.promise)
    const onConfirmed = vi.fn()
    const onOperation = vi.fn()
    const cancel = vi.fn()
    const flow = createRemoveConfirmationFlow({
      schedule: callback => {
        expiry = callback
        return 17
      },
      cancel,
      onConfirmChange,
    })
    const runRemoval = () => runGuardedQuickActionMutation({
      widgetId: 'timer-1',
      request,
      successMessage: 'Removido.',
      fallbackMessage: 'Falhou.',
      onConfirmed,
      isCurrent: () => true,
      onOperation,
    })

    await flow.click(runRemoval)
    expect(request).not.toHaveBeenCalled()
    expect(onConfirmChange).toHaveBeenLastCalledWith(true)

    const secondClick = flow.click(runRemoval)
    const repeatedSecondClick = flow.click(runRemoval)
    expect(request).toHaveBeenCalledOnce()
    expect(onConfirmChange).toHaveBeenLastCalledWith(false)
    expect(cancel).toHaveBeenCalledOnce()
    expect(cancel).toHaveBeenCalledWith(17)

    requestPending.resolve({ status: 'success' })
    await Promise.all([secondClick, repeatedSecondClick])

    expect(onConfirmed).toHaveBeenCalledOnce()
    expect(onOperation).toHaveBeenCalledOnce()
    expect(expiry).not.toBeNull()
    flow.dispose()
  })
})
