import { describe, expect, it } from 'vitest'
import { initialLayers, pruneBehind, pushLayer, showLayer } from './skinLayers'

describe('skin layers', () => {
  it('starts with one hidden layer that appears once it has loaded', () => {
    const layers = initialLayers('<a>')

    expect(layers).toEqual([{ key: 0, html: '<a>', shown: false }])
    expect(showLayer(layers, 0)[0].shown).toBe(true)
  })

  it('stacks a new skin on top and keeps the old one visible underneath', () => {
    const shown = showLayer(initialLayers('<a>'), 0)
    const next = pushLayer(shown, '<b>')

    expect(next.map(layer => [layer.html, layer.shown])).toEqual([['<a>', true], ['<b>', false]])
  })

  it('ignores an unchanged skin', () => {
    const layers = showLayer(initialLayers('<a>'), 0)

    expect(pushLayer(layers, '<a>')).toBe(layers)
  })

  it('drops layers that never appeared when another swap arrives first', () => {
    const base = showLayer(initialLayers('<a>'), 0)
    const afterB = pushLayer(base, '<b>')
    const afterC = pushLayer(afterB, '<c>')

    expect(afterC.map(layer => layer.html)).toEqual(['<a>', '<c>'])
    expect(afterC[1].key).toBeGreaterThan(afterB[1].key)
  })

  it('replaces the very first layer if the skin changes before it ever loaded', () => {
    expect(pushLayer(initialLayers('<a>'), '<b>').map(layer => layer.html)).toEqual(['<b>'])
  })

  it('prunes what is underneath only after the new layer is shown', () => {
    const stacked = pushLayer(showLayer(initialLayers('<a>'), 0), '<b>')

    expect(pruneBehind(stacked, 1)).toBe(stacked)
    const shown = showLayer(stacked, 1)
    expect(pruneBehind(shown, 1).map(layer => layer.html)).toEqual(['<b>'])
  })
})
