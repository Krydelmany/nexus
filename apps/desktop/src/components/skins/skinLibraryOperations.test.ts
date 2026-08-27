import { describe, expect, it, vi } from 'vitest'
import {
  runApplySkinOperation,
  runClearSkinOperation,
  runDeleteSkinOperation,
} from './skinLibraryOperations'

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise
    reject = rejectPromise
  })
  return { promise, resolve, reject }
}

describe('skin library operations', () => {
  it('applies to the captured widget instance and confirms only after success', async () => {
    const pending = deferred<{ status: 'ok' }>()
    const requestApply = vi.fn(() => pending.promise)
    const onConfirmed = vi.fn()

    const operation = runApplySkinOperation({
      skinId: 'skin-1',
      targetWidgetId: 'deck-second',
      requestApply,
      onConfirmed,
    })

    expect(requestApply).toHaveBeenCalledWith('skin-1', 'deck-second')
    expect(onConfirmed).not.toHaveBeenCalled()
    pending.resolve({ status: 'ok' })

    await expect(operation).resolves.toEqual({ ok: true, message: 'Skin aplicada com sucesso.' })
    expect(onConfirmed).toHaveBeenCalledWith('deck-second')
  })

  it('does not confirm a failed apply operation', async () => {
    const onConfirmed = vi.fn()
    const requestApply = vi.fn().mockRejectedValue(new Error('Skin incompatível.'))

    await expect(runApplySkinOperation({
      skinId: 'skin-1',
      targetWidgetId: 'media-1',
      requestApply,
      onConfirmed,
    })).resolves.toEqual({ ok: false, message: 'Skin incompatível.' })

    expect(onConfirmed).not.toHaveBeenCalled()
  })

  it('clears the captured target and confirms its mutation', async () => {
    const requestClear = vi.fn().mockResolvedValue({ status: 'ok' })
    const onConfirmed = vi.fn()

    await expect(runClearSkinOperation({
      targetWidgetId: 'monitor-2',
      requestClear,
      onConfirmed,
    })).resolves.toEqual({ ok: true, message: 'Aparência nativa restaurada.' })

    expect(requestClear).toHaveBeenCalledWith('monitor-2')
    expect(onConfirmed).toHaveBeenCalledWith('monitor-2')
  })

  it('reports delete failures without presenting success', async () => {
    await expect(runDeleteSkinOperation({
      skinId: 'skin-1',
      requestDelete: vi.fn().mockRejectedValue(new Error('Skin em uso.')),
    })).resolves.toEqual({ ok: false, message: 'Skin em uso.' })
  })
})
