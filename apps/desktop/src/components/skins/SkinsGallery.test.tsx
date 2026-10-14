import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import type { SkinFilterKey, SkinMeta } from '../widget-studio/widgetStudioState'
import { SkinsGalleryView, type SkinsGalleryViewProps } from './SkinsGallery'

const deckSkin: SkinMeta = {
  id: 'deck-skin', name: 'Casa Neon', widget_type: 'button_grid', created_at: '2026-08-26', html_length: 120,
}
const mediaSkin: SkinMeta = {
  id: 'media-skin', name: 'Player Terminal', widget_type: 'media_player', created_at: '2026-08-26', html_length: 160,
}

function renderSkinView({
  targetWidget = null,
  filter = 'all',
  skins = [],
  phase = 'ready',
  refreshError = null,
}: {
  targetWidget?: Widget | null
  filter?: SkinFilterKey
  skins?: SkinMeta[]
  phase?: 'loading' | 'ready' | 'error'
  refreshError?: string | null
} = {}) {
  const props: SkinsGalleryViewProps = {
    state: {
      phase,
      skins,
      htmls: {},
      previewErrors: {},
      refreshing: false,
      refreshError,
      activeRequestId: 1,
      loaded: phase === 'ready',
    },
    deviceWidgets: targetWidget ? [targetWidget] : [],
    targetWidget,
    filter,
    busyOperationKeys: new Set(),
    deleteConfirmSkinId: null,
    selectedSkinId: null,
    feedbackByOperationKey: {},
    onFilterChange: vi.fn(),
    onApply: vi.fn(),
    onDelete: vi.fn(),
    onOpenDetail: vi.fn(),
    onClearTargetSkin: vi.fn(),
    onOpenDevice: vi.fn(),
    onRetry: vi.fn(),
  }
  return renderToStaticMarkup(<SkinsGalleryView {...props} />)
}

describe('SkinsGalleryView', () => {
  it('uses the selected instance as the explicit skin target', () => {
    const markup = renderSkinView({
      targetWidget: {
        id: 'deck-second', type: 'button_grid', label: 'Casa', buttons: [], columns: 2,
      } as Widget,
      filter: 'compatible',
      skins: [deckSkin, mediaSkin],
    })

    expect(markup).toContain('Aplicar em Casa')
    expect(markup).toContain('Compatíveis')
    expect(markup).toContain(deckSkin.name)
    expect(markup).not.toContain(mediaSkin.name)
  })

  it('keeps all skins visible without a target', () => {
    const markup = renderSkinView({ targetWidget: null, filter: 'all', skins: [deckSkin, mediaSkin] })

    expect(markup).toContain(deckSkin.name)
    expect(markup).toContain(mediaSkin.name)
    expect(markup).toContain('Selecione um widget para aplicar')
  })

  it('renders a single type segmented control without counts and without a target', () => {
    const markup = renderSkinView({ targetWidget: null, skins: [deckSkin, mediaSkin] })

    // Sem alvo: "Compatíveis" não faz sentido e some — ficam Todas + os tipos.
    expect(markup).toContain('aria-label="Filtrar skins"')
    expect(markup).toContain('>Todas</button>')
    expect(markup).toContain('>Mídia</button>')
    expect(markup).toContain('>Monitor</button>')
    expect(markup).toContain('>Deck</button>')
    expect(markup).not.toContain('Compatíveis')
    // Sem contagem nos chips: o número vive na grade de cards.
    expect(markup).not.toContain('Mídia (1)')
    expect(markup).not.toContain('Monitor (0)')
  })

  it('keeps incompatible skins visible but unavailable in the full library', () => {
    const markup = renderSkinView({
      targetWidget: { id: 'media-1', type: 'media_player', label: 'Mídia' } as Widget,
      filter: 'all',
      skins: [deckSkin, mediaSkin],
    })

    expect(markup).toContain(deckSkin.name)
    expect(markup).toContain('Tipo incompatível')
    expect(markup).toContain('Aplicar em Mídia')
  })

  it('renders initial and preserved-data failures distinctly', () => {
    expect(renderSkinView({ phase: 'error' })).toContain('Tentar novamente')
    expect(renderSkinView({ phase: 'ready', refreshError: 'Dados anteriores preservados.', skins: [deckSkin] }))
      .toContain('Dados anteriores preservados')
  })

  it('gives an empty library one concrete next action', () => {
    const markup = renderSkinView({ phase: 'ready', skins: [] })

    expect(markup).toContain('Sua biblioteca ainda está vazia')
    expect(markup).toContain('Ver widgets ativos')
  })
})
