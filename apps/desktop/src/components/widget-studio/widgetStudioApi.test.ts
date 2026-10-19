import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  requestApplySkin,
  requestSkinDetail,
  requestSkinLibrary,
  requestWidgetConfig,
  requestWidgetMove,
  requestWidgetResize,
  requestWidgetResizePreview,
} from './widgetStudioApi'

afterEach(() => vi.unstubAllGlobals())

describe('widget studio API', () => {
  it('accepts a layout that holds a plugin action panel', async () => {
    // Antes o validador não conhecia action_panel e recusava o layout inteiro:
    // mover qualquer widget falhava com a luz de foco na tela.
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok',
      layout: { columns: 4, widgets: [{ id: 'action_panel_focus-light', type: 'action_panel', plugin_id: 'focus-light', label: 'Luz de foco' }] },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })))

    const response = await requestWidgetMove('action_panel_focus-light', 1, 1)

    expect(response.layout.widgets[0]).toMatchObject({ type: 'action_panel', plugin_id: 'focus-light' })
  })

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

  it('sends explicit move and widget configuration targets', async () => {
    const successfulResponse = () => new Response(JSON.stringify({
      status: 'ok', layout: { columns: 4, widgets: [] },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(successfulResponse())
      .mockResolvedValueOnce(successfulResponse())
    vi.stubGlobal('fetch', fetchMock)

    await requestWidgetMove('timer-1', 2, 1)
    await requestWidgetConfig('html-1', { title: 'Foco' })

    expect(fetchMock).toHaveBeenNthCalledWith(1, expect.stringContaining('/api/widget/move'), expect.objectContaining({
      body: JSON.stringify({ widget_id: 'timer-1', grid_column: 2, grid_row: 1 }),
    }))
    expect(fetchMock).toHaveBeenNthCalledWith(2, expect.stringContaining('/api/widget/config'), expect.objectContaining({
      body: JSON.stringify({ widget_id: 'html-1', config: { title: 'Foco' } }),
    }))
  })

  it('accepts every preset size in a layout response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok',
      layout: {
        columns: 4,
        widgets: [
          { id: 'w-wide', type: 'clock', size: 'wide', use_24h: true, show_seconds: false, show_date: true },
          { id: 'w-big', type: 'clock', size: 'big', use_24h: true, show_seconds: false, show_date: true },
          { id: 'w-banner', type: 'clock', size: 'banner', use_24h: true, show_seconds: false, show_date: true },
          { id: 'w-column', type: 'clock', size: 'column', use_24h: true, show_seconds: false, show_date: true },
          { id: 'w-portrait', type: 'clock', size: 'portrait', use_24h: true, show_seconds: false, show_date: true },
          { id: 'w-hero', type: 'clock', size: 'hero', use_24h: true, show_seconds: false, show_date: true },
        ],
      },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })))

    await expect(requestWidgetResize('media-1', 'hero')).resolves.toMatchObject({ status: 'ok' })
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

  describe('resize preview', () => {
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
      status, headers: { 'Content-Type': 'application/json' },
    })

    it('asks the Core to simulate the size and returns the resulting widgets', async () => {
      const fetchMock = vi.fn().mockResolvedValue(json({
        status: 'ok',
        layout: { columns: 4, widgets: [{ id: 'w1', type: 'clock', size: 'wide', use_24h: true, show_seconds: false, show_date: true }] },
      }))
      vi.stubGlobal('fetch', fetchMock)

      const preview = await requestWidgetResizePreview('w1', 'wide')

      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/widget/resize/preview'), expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ widget_id: 'w1', size: 'wide' }),
      }))
      expect(preview).toMatchObject({ status: 'ok' })
      expect(preview.status === 'ok' && preview.widgets).toHaveLength(1)
    })

    it('treats "does not fit" as a result, not as a failure', async () => {
      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json({ status: 'error', message: 'Não cabe na grade.' })))

      await expect(requestWidgetResizePreview('w1', 'banner')).resolves.toEqual({
        status: 'blocked', message: 'Não cabe na grade.',
      })
    })

    it('throws on transport failures so callers do not mistake them for "does not fit"', async () => {
      vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))
      await expect(requestWidgetResizePreview('w1', 'wide')).rejects.toThrow('Não foi possível simular o tamanho.')

      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })))
      await expect(requestWidgetResizePreview('w1', 'wide')).rejects.toThrow('Não foi possível simular o tamanho.')

      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json({ status: 'ok' })))
      await expect(requestWidgetResizePreview('w1', 'wide')).rejects.toThrow('Não foi possível simular o tamanho.')
    })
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
