import { describe, expect, it } from 'vitest'
import {
  initialPreviewFrameState,
  previewFrameReducer,
  visiblePreviewDoc,
} from './previewFrameState'
import type { PreviewFrameState } from './previewFrameState'

const loaded = (state: PreviewFrameState, key: number) => previewFrameReducer(state, { type: 'loaded', key })
const withDoc = (state: PreviewFrameState, srcDoc: string) => previewFrameReducer(state, { type: 'doc', srcDoc })

describe('previewFrameReducer', () => {
  it('starts with one pending document and nothing visible', () => {
    const state = initialPreviewFrameState('A')

    expect(state.docs).toEqual([{ key: 0, srcDoc: 'A', loaded: false }])
    expect(visiblePreviewDoc(state)).toBeUndefined()
  })

  it('keeps showing the current document while the new one loads', () => {
    const shown = loaded(initialPreviewFrameState('A'), 0)
    const swapping = withDoc(shown, 'B')

    expect(swapping.docs.map(doc => [doc.srcDoc, doc.loaded])).toEqual([['A', true], ['B', false]])
    expect(visiblePreviewDoc(swapping)?.srcDoc).toBe('A')
  })

  it('shows the new document once it has loaded, then drops the covered one', () => {
    const swapping = withDoc(loaded(initialPreviewFrameState('A'), 0), 'B')
    const covered = loaded(swapping, 1)

    expect(visiblePreviewDoc(covered)?.srcDoc).toBe('B')
    expect(covered.docs).toHaveLength(2) // o antigo segue por baixo durante o fade

    const settled = previewFrameReducer(covered, { type: 'settle' })
    expect(settled.docs.map(doc => doc.srcDoc)).toEqual(['B'])
  })

  it('does not drop the visible document before the new one is ready', () => {
    const swapping = withDoc(loaded(initialPreviewFrameState('A'), 0), 'B')

    expect(previewFrameReducer(swapping, { type: 'settle' })).toBe(swapping)
  })

  it('only keeps the latest request when several arrive before any loads', () => {
    let state = loaded(initialPreviewFrameState('A'), 0)
    state = withDoc(state, 'B')
    state = withDoc(state, 'C')
    state = withDoc(state, 'D')

    expect(state.docs.map(doc => doc.srcDoc)).toEqual(['A', 'D'])
    expect(visiblePreviewDoc(state)?.srcDoc).toBe('A')
  })

  it('replaces a first document that never finished loading', () => {
    const state = withDoc(initialPreviewFrameState('A'), 'B')

    expect(state.docs.map(doc => doc.srcDoc)).toEqual(['B'])
  })

  it('ignores the same document and a load from a document that was dropped', () => {
    const state = initialPreviewFrameState('A')

    expect(withDoc(state, 'A')).toBe(state)
    const replaced = withDoc(state, 'B')
    expect(loaded(replaced, 0).docs.map(doc => doc.loaded)).toEqual([false])
  })

  it('never reuses a key, so a returning document gets a fresh iframe', () => {
    let state = loaded(initialPreviewFrameState('A'), 0)
    state = withDoc(state, 'B')
    state = previewFrameReducer(loaded(state, 1), { type: 'settle' })
    state = withDoc(state, 'A')

    expect(state.docs.map(doc => doc.key)).toEqual([1, 2])
  })
})
