import { describe, expect, it } from 'vitest'
import studioCss from './widget-studio.css?raw'

describe('widget studio visual contract', () => {
  it('contains responsive, focus and reduced-motion rules', () => {
    expect(studioCss).toContain('.widget-studio')
    expect(studioCss).toContain(".device-miniature__cell[data-selected='true']")
    expect(studioCss).toContain(".device-miniature__cell[data-confirmed='true']")
    expect(studioCss).toContain(':focus-visible')
    expect(studioCss).toContain('@media (max-width: 1099px)')
    expect(studioCss).toContain('@media (prefers-reduced-motion: reduce)')
    expect(studioCss).toContain('@media (forced-colors: active)')
    expect(studioCss).toContain('@keyframes studio-sync-pulse')
    expect(studioCss).toContain('.widget-studio__commandbar')
    expect(studioCss).toContain('.device-workspace__ruler')
    expect(studioCss).toContain('.widget-inspector__header')
    expect(studioCss).toContain('.widget-inspector__sizes')
    expect(studioCss).toContain('.widget-inspector__danger')
  })

  // O 8d47282 havia limitado o movimento à confirmação; a pedido, o estúdio
  // voltou a ter entrada animada (com stagger nos cards). O reduced-motion
  // continua neutralizando tudo (assert acima).
  it('replays the studio entrance motion and keeps confirmation feedback', () => {
    expect(studioCss).toContain('@keyframes studio-sync-pulse')
    expect(studioCss).toContain('@keyframes studio-enter')
    expect(studioCss).toContain('@keyframes studio-panel-enter')
    expect(studioCss).toContain('@keyframes studio-tab-enter')
    expect(studioCss).toContain('animation-delay: var(--studio-card-delay, 0ms)')
    expect(studioCss).not.toContain('animation: msgIn')
  })
})
