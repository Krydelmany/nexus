import { describe, expect, it } from 'vitest'
import studioCss from './widget-studio.css?raw'
import studioTheme from './widgetStudioTheme.ts?raw'

describe('widget studio visual contract', () => {
  it('contains responsive, focus and reduced-motion rules', () => {
    expect(studioCss).toContain('.widget-studio')
    expect(studioCss).toContain(".device-miniature__cell[data-selected='true']")
    expect(studioCss).toContain(".device-miniature__cell[data-confirmed='true']")
    expect(studioCss).toContain(':focus-visible')
    expect(studioCss).toContain('@media (max-width: 1279px)')
    expect(studioCss).toContain('@media (max-width: 1023px)')
    expect(studioCss).toContain('@media (prefers-reduced-motion: reduce)')
    expect(studioCss).toContain('@media (forced-colors: active)')
    expect(studioCss).toContain('@keyframes studio-sync-pulse')
    expect(studioCss).toContain('.widget-studio__topbar')
    expect(studioCss).toContain('.widget-studio__desk')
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

  it('exposes the semantic token scale used by the studio shell', () => {
    // Fundo → estado do componente → borda/foco → texto, com nomes semânticos.
    for (const token of [
      '--studio-bg',
      '--studio-stage',
      '--studio-stage-line',
      '--studio-surface',
      '--studio-surface-raised',
      '--studio-surface-hover',
      '--studio-border',
      '--studio-border-strong',
      '--studio-focus-ring',
      '--studio-text',
      '--studio-muted',
      '--studio-text-faint',
      '--studio-radius-sm',
      '--studio-shadow',
    ]) {
      expect(studioTheme).toContain(`'${token}'`)
    }
    // Tokens sem uso saíram do mapa (o CSS não consome mais).
    expect(studioTheme).not.toContain('--studio-surface-soft')
    expect(studioTheme).not.toContain('--studio-subdued')
    expect(studioTheme).not.toContain('--studio-action-contrast')
  })

  it('keeps controls consistent and drops dead grid declarations', () => {
    expect(studioCss).toContain('.widget-studio .studio-button--ghost')
    expect(studioCss).toContain('.widget-studio :where(input, select, textarea)')
    expect(studioCss).toContain('var(--studio-focus-ring')
    // Regras mortas: containers flex que ainda recebiam grid-column/grid-template.
    expect(studioCss).not.toContain('grid-column: auto;')
    expect(studioCss).not.toContain('grid-template-columns: 1fr;\n  }')
  })

  it('has no rules swallowed by an unclosed comment', () => {
    // Regressão real: um comentário sem fechar engoliu as regras de feedback,
    // actions e pressed — invisível para toContain no CSS cru, então o teste
    // remove os comentários antes de procurar os seletores.
    const liveCss = studioCss.replace(/\/\*[\s\S]*?\*\//g, '')
    for (const selector of [
      '.studio-skins__target-chip',
      ".studio-skins__target-chip[aria-checked='true']",
      '.widget-inspector__sizes',
      '.widget-inspector__actions',
      '.studio-skins__filters',
      '.skin-card__actions',
      '.studio-occupancy-rail__grid',
    ]) {
      expect(liveCss).toContain(selector)
    }
  })
})
