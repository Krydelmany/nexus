import { afterEach, describe, expect, it, vi } from 'vitest'
import { changeProvider, loadProviders, PROVIDER_CHANGED_EVENT } from './providerApi'

const catalogue = {
  current: 'opencode_go',
  current_label: 'OpenCode Go',
  current_model: 'deepseek-v4.1-flash',
  current_model_label: 'DeepSeek V4.1 Flash',
  providers: [
    { id: 'gemini', label: 'Gemini', available: true, default_model: 'gemini-3.6-flash' },
    { id: 'opencode_go', label: 'OpenCode Go', available: true, default_model: 'deepseek-v4.1-flash' },
  ],
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('provider settings API', () => {
  it('parses a valid provider catalogue', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(catalogue))))
    await expect(loadProviders()).resolves.toEqual({
      current: 'opencode_go',
      currentLabel: 'OpenCode Go',
      currentModel: 'deepseek-v4.1-flash',
      currentModelLabel: 'DeepSeek V4.1 Flash',
      providers: [
        { id: 'gemini', label: 'Gemini', available: true, defaultModel: 'gemini-3.6-flash' },
        { id: 'opencode_go', label: 'OpenCode Go', available: true, defaultModel: 'deepseek-v4.1-flash' },
      ],
    })
  })

  it.each([
    null,
    {},
    { ...catalogue, current: '' },
    { ...catalogue, current_label: '' },
    { ...catalogue, providers: [{ id: 'x' }] },
    { ...catalogue, providers: 'invalid' },
  ])('rejects unusable catalogue data: %j', async data => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(data))))
    await expect(loadProviders()).rejects.toThrow()
  })

  it('posts the chosen provider and emits the change event', async () => {
    const dispatch = vi.fn()
    vi.stubGlobal('window', { dispatchEvent: dispatch })
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({
      status: 'ok',
      provider: 'gemini',
      provider_label: 'Gemini',
      current_model: 'gemini-3.6-flash',
    })))
    vi.stubGlobal('fetch', fetchMock)

    await expect(changeProvider('gemini')).resolves.toEqual({
      id: 'gemini', label: 'Gemini', currentModel: 'gemini-3.6-flash',
    })
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/provider'),
      expect.objectContaining({ method: 'POST', body: '{"provider_id":"gemini"}' }),
    )
    expect(dispatch).toHaveBeenCalledTimes(1)
    const event = dispatch.mock.calls[0][0] as CustomEvent
    expect(event.type).toBe(PROVIDER_CHANGED_EVENT)
    expect(event.detail).toEqual({ id: 'gemini', label: 'Gemini', currentModel: 'gemini-3.6-flash' })
  })

  it('surfaces the backend message when the switch is refused', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(
      JSON.stringify({ status: 'error', message: 'API key ausente' }),
    )))
    await expect(changeProvider('opencode_go')).rejects.toThrow('API key ausente')
  })
})
