import { afterEach, describe, expect, it, vi } from 'vitest'
import { requestApplySkin, requestSkinDetail, requestSkinLibrary, requestWidgetResize } from './widgetStudioApi'

afterEach(() => vi.unstubAllGlobals())

describe('widget studio API', () => {
  it('sends the explicit resize target', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok', layout: { columns: 4, widgets: [] },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)

    await requestWidgetResize('media-1', 'large')

    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/widget/resize'), expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ widget_id: 'media-1', size: 'large' }),
    }))
  })

  it('rejects optimistic skin success when the backend reports an error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'error', message: 'Tipo incompatível.',
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })))

    await expect(requestApplySkin('skin-1', 'timer-1')).rejects.toThrow('Tipo incompatível.')
  })

  it('surfaces library HTTP failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })))
    await expect(requestSkinLibrary()).rejects.toThrow('Não foi possível carregar as skins.')
  })

  it('rejects a malformed successful resize response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: 'ok' }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })))

    await expect(requestWidgetResize('media-1', 'large')).rejects.toThrow('Não foi possível redimensionar o widget.')
  })

  it('rejects a successful resize response with an unknown widget type', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok',
      layout: { columns: 4, widgets: [{ id: 'unknown-1', type: 'bogus' }] },
    }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })))

    await expect(requestWidgetResize('media-1', 'large')).rejects.toThrow('Não foi possível redimensionar o widget.')
  })

  it('rejects a successful resize response with invalid layout theme fields', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok',
      layout: { columns: 4, widgets: [], theme: { '--surface-1': 42 } },
    }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })))

    await expect(requestWidgetResize('media-1', 'large')).rejects.toThrow('Não foi possível redimensionar o widget.')
  })

  it('rejects a malformed skin library response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ skins: {} }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })))

    await expect(requestSkinLibrary()).rejects.toThrow('Não foi possível carregar as skins.')
  })

  it('rejects library metadata without its required html length', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      skins: [{
        id: 'skin-1', name: 'Terminal', widget_type: 'media_player', created_at: '2026-08-26',
      }],
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })))

    await expect(requestSkinLibrary()).rejects.toThrow('Não foi possível carregar as skins.')
  })

  it('accepts complete skin library metadata', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      skins: [{
        id: 'skin-1', name: 'Terminal', widget_type: 'media_player', created_at: '2026-08-26', html_length: 120,
      }],
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })))

    await expect(requestSkinLibrary()).resolves.toMatchObject({ skins: [{ id: 'skin-1', html_length: 120 }] })
  })

  it('rejects skin detail without HTML', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok',
      skin: { id: 'skin-1', name: 'Terminal', widget_type: 'media_player', created_at: '2026-08-26' },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })))

    await expect(requestSkinDetail('skin-1')).rejects.toThrow('Não foi possível carregar o preview.')
  })

  it('accepts complete skin detail', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok',
      skin: {
        id: 'skin-1', name: 'Terminal', widget_type: 'media_player', created_at: '2026-08-26', html: '<div />',
      },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })))

    await expect(requestSkinDetail('skin-1')).resolves.toMatchObject({
      skin: { id: 'skin-1', html: '<div />' },
    })
  })
})
