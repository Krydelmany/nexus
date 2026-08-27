import { describe, expect, it } from 'vitest'
import { INITIAL_SKIN_LIBRARY_STATE, skinLibraryReducer } from './skinLibraryState'

const terminalSkin = {
  id: 'skin-1',
  name: 'Terminal',
  widget_type: 'media_player' as const,
  created_at: '2026-08-26',
  html_length: 120,
}

describe('skinLibraryReducer', () => {
  it('keeps previous skins when refresh fails', () => {
    const loading = skinLibraryReducer(INITIAL_SKIN_LIBRARY_STATE, { type: 'request', requestId: 1 })
    const ready = skinLibraryReducer(loading, {
      type: 'success', requestId: 1, skins: [terminalSkin], htmls: { 'skin-1': '<div />' },
    })
    const refreshing = skinLibraryReducer(ready, { type: 'request', requestId: 2 })
    const stale = skinLibraryReducer(refreshing, { type: 'failure', requestId: 2 })

    expect(stale.phase).toBe('ready')
    expect(stale.skins).toEqual([terminalSkin])
    expect(stale.htmls).toEqual({ 'skin-1': '<div />' })
    expect(stale.refreshError).toBe('Não foi possível atualizar as skins. Dados anteriores preservados.')
  })

  it('keeps a previously loaded empty library when its refresh fails', () => {
    const loading = skinLibraryReducer(INITIAL_SKIN_LIBRARY_STATE, { type: 'request', requestId: 1 })
    const empty = skinLibraryReducer(loading, { type: 'success', requestId: 1, skins: [], htmls: {} })
    const refreshing = skinLibraryReducer(empty, { type: 'request', requestId: 2 })
    const stale = skinLibraryReducer(refreshing, { type: 'failure', requestId: 2 })

    expect(stale.phase).toBe('ready')
    expect(stale.loaded).toBe(true)
    expect(stale.refreshError).toContain('Dados anteriores preservados')
  })

  it('shows an actionable error when the initial load fails', () => {
    const loading = skinLibraryReducer(INITIAL_SKIN_LIBRARY_STATE, { type: 'request', requestId: 1 })
    const failed = skinLibraryReducer(loading, { type: 'failure', requestId: 1 })

    expect(failed.phase).toBe('error')
    expect(failed.skins).toEqual([])
    expect(failed.loaded).toBe(false)
  })

  it('ignores a response from an older request', () => {
    const current = skinLibraryReducer(INITIAL_SKIN_LIBRARY_STATE, { type: 'request', requestId: 2 })
    const stale = skinLibraryReducer(current, {
      type: 'success', requestId: 1, skins: [terminalSkin], htmls: {},
    })

    expect(stale).toBe(current)
  })
})
