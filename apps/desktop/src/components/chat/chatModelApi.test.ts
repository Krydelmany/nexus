import { afterEach, describe, expect, it, vi } from 'vitest'
import { changeChatModel, loadChatModels, MODEL_CATALOGUE_TIMEOUT_MS } from './chatModelApi'

const catalogue = { current_model: 'fast', current_label: 'Flash', provider: 'opencode_go', provider_label: 'OpenCode Go', fallback_provider_label: 'Gemini', available: [{ id: 'fast', label: 'Flash' }, { id: 'pro', label: 'Pro' }] }
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})
describe('chat model responses', () => {
  it('times out a catalogue request that remains pending for 8 seconds', async () => {
    vi.useFakeTimers()
    let requestSignal: AbortSignal | undefined
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) => {
      requestSignal = init?.signal as AbortSignal | undefined
      return new Promise<Response>(() => undefined)
    }))
    const result = loadChatModels()
    let outcome: unknown
    void result.then(value => { outcome = value }, error => { outcome = error })
    await vi.advanceTimersByTimeAsync(7_999)
    expect(requestSignal?.aborted).toBe(false)
    expect(outcome).toBeUndefined()
    await vi.advanceTimersByTimeAsync(1)
    expect(outcome).toBeInstanceOf(Error)
    expect((outcome as Error).message).toContain('tempo')
    expect(requestSignal?.aborted).toBe(true)
  })
  it('keeps the catalogue deadline active while the response body is pending', async () => {
    vi.useFakeTimers()
    let requestSignal: AbortSignal | undefined
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init?: RequestInit) => {
      requestSignal = init?.signal as AbortSignal | undefined
      return {
        ok: true,
        status: 200,
        json: () => new Promise<unknown>(() => undefined),
      } as Response
    }))

    const result = loadChatModels()
    let outcome: unknown
    void result.then(value => { outcome = value }, error => { outcome = error })

    await vi.advanceTimersByTimeAsync(MODEL_CATALOGUE_TIMEOUT_MS - 1)
    expect(outcome).toBeUndefined()
    expect(requestSignal?.aborted).toBe(false)

    await vi.advanceTimersByTimeAsync(1)
    expect(outcome).toBeInstanceOf(Error)
    expect((outcome as Error).message).toContain('tempo')
    expect(requestSignal?.aborted).toBe(true)
  })
  it('forwards external cancellation while the response body is pending', async () => {
    const controller = new AbortController()
    let requestSignal: AbortSignal | undefined
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init?: RequestInit) => {
      requestSignal = init?.signal as AbortSignal | undefined
      return {
        ok: true,
        status: 200,
        json: () => new Promise<unknown>(() => undefined),
      } as Response
    }))

    const result = loadChatModels(controller.signal)
    await Promise.resolve()
    await Promise.resolve()
    controller.abort()

    await expect(result).rejects.toMatchObject({ name: 'AbortError' })
    expect(requestSignal?.aborted).toBe(true)
  })
  it('rejects failed HTTP loads even if the body looks like a catalogue', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(catalogue), { status: 503 })))
    await expect(loadChatModels()).rejects.toThrow()
  })
  it.each([null, {}, { ...catalogue, current_model: '' }, { ...catalogue, available: [{}] }, { ...catalogue, available: 'invalid' }])('rejects unusable catalogue data: %j', async data => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(data))))
    await expect(loadChatModels()).rejects.toThrow()
  })
  it('can retry a failed load and return a usable catalogue', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(new Response(JSON.stringify(catalogue))))
    await expect(loadChatModels()).rejects.toThrow('offline')
    await expect(loadChatModels()).resolves.toEqual({
      current: { id: 'fast', label: 'Flash' },
      models: [{ id: 'fast', label: 'Flash' }, { id: 'pro', label: 'Pro' }],
      provider: { id: 'opencode_go', label: 'OpenCode Go' },
      fallbackProviderLabel: 'Gemini',
    })
  })
  it('degrades gracefully when the provider metadata is absent', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({
      current_model: 'fast', current_label: 'Flash', available: [{ id: 'fast', label: 'Flash' }],
    }))))
    await expect(loadChatModels()).resolves.toMatchObject({
      provider: null,
      fallbackProviderLabel: null,
    })
  })
  it('rejects a successful switch response without the confirmed model identity', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ status: 'ok' }))))
    await expect(changeChatModel('pro')).rejects.toThrow()
  })
  it('rejects failed switches without returning a replacement model', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ status: 'error', message: 'Unavailable' }), { status: 503 })))
    await expect(changeChatModel('pro')).rejects.toThrow()
  })
  it('sends the chosen identity to the existing endpoint and preserves cancellation', async () => {
    const controller = new AbortController()
    const fetchModel = vi.fn(async () => new Response(JSON.stringify({ status: 'ok', current_model: 'pro', label: 'Pro' })))
    vi.stubGlobal('fetch', fetchModel)
    await expect(changeChatModel('pro', controller.signal)).resolves.toEqual({ id: 'pro', label: 'Pro' })
    expect(fetchModel).toHaveBeenCalledWith(expect.stringContaining('/api/model'), expect.objectContaining({ method: 'POST', body: '{"model_id":"pro"}', signal: expect.any(AbortSignal) }))
  })
  it('times out a model switch whose POST remains pending', async () => {
    vi.useFakeTimers()
    let requestSignal: AbortSignal | undefined
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) => {
      requestSignal = init?.signal as AbortSignal | undefined
      return new Promise<Response>(() => undefined)
    }))

    const result = changeChatModel('pro')
    let outcome: unknown
    void result.then(value => { outcome = value }, error => { outcome = error })

    await vi.advanceTimersByTimeAsync(MODEL_CATALOGUE_TIMEOUT_MS)
    expect(outcome).toBeInstanceOf(Error)
    expect((outcome as Error).message).toContain('tempo')
    expect(requestSignal?.aborted).toBe(true)
  })
})
