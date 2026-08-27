import { describe, expect, it } from 'vitest'
import studioCss from './widget-studio.css?raw'

describe('widget studio visual contract', () => {
  it('contains responsive, focus and reduced-motion rules', () => {
    expect(studioCss).toContain('.widget-studio')
    expect(studioCss).toContain('.device-miniature__cell[data-selected="true"]')
    expect(studioCss).toContain('.device-miniature__cell[data-confirmed="true"]')
    expect(studioCss).toContain(':focus-visible')
    expect(studioCss).toContain('@media (max-width: 1099px)')
    expect(studioCss).toContain('@media (prefers-reduced-motion: reduce)')
    expect(studioCss).toContain('@keyframes studio-panel-enter')
    expect(studioCss).toContain('@keyframes studio-selection-pulse')
    expect(studioCss).toContain('@keyframes studio-tab-enter')
    expect(studioCss).toContain('.widget-inspector__header')
    expect(studioCss).toContain('.widget-inspector__sizes')
    expect(studioCss).toContain('.widget-inspector__danger')
  })

  it('uses the real studio motion names instead of the missing msgIn keyframe', () => {
    expect(studioCss).toContain('@keyframes studio-enter')
    expect(studioCss).not.toContain('animation: msgIn')
  })
})
