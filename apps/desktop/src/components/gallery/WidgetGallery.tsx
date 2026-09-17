import { useEffect, useRef, useState } from 'react'
import type { Widget, WidgetSize } from 'shared-types'
import { DEFAULT_WIDGET_SIZE, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { QuickAction, QuickActionResult } from '../../types/desktop'
import { WidgetMiniature } from '../widgets/DeviceMiniature'
import { AppDeckModal } from './AppDeckModal'
import {
  CATALOG_GROUP_META,
  WIDGET_CATALOG_ITEMS,
  formatWidgetSize,
  type WidgetCatalogGroup,
  type WidgetCatalogItem,
} from '../widget-studio/widgetCatalog'

const APP_DECK_PREVIEW: Widget = {
  id: 'gallery-app-deck',
  type: 'button_grid',
  label: 'Programas',
  columns: 3,
  buttons: [
    { label: 'Spotify', icon: '🎵', action: { command: 'app.open' } },
    { label: 'Discord', icon: '💬', action: { command: 'app.open' } },
    { label: 'Navegador', icon: '🌐', action: { command: 'app.open' } },
  ],
}
const APP_DECK_KEY = 'app-deck'

type Feedback = { kind: 'success' | 'error' | 'info'; text: string }

const GROUP_ORDER: WidgetCatalogGroup[] = ['essentials', 'data', 'controls']

function OccupancyRail({ size }: { size: WidgetSize }) {
  const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
  const cells = Array.from({ length: 16 }, (_, i) => {
    const r = Math.floor(i / 4)
    const c = i % 4
    const occupied = r < rows && c < cols
    return (
      <span
        key={i}
        className="studio-occupancy-cell"
        data-occupied={occupied}
        aria-hidden="true"
      />
    )
  })

  return (
    <div className="studio-occupancy-rail" aria-hidden="true">
      <div className="studio-occupancy-rail__grid" data-cols={cols} data-rows={rows}>
        {cells}
      </div>
      <span className="studio-occupancy-rail__label">
        ocupa {cols}×{rows} no 800×480
      </span>
    </div>
  )
}

export function WidgetGallery({
  handleQuickAction,
  removeWidget,
  deviceWidgets,
  isGenerating,
  onWidgetAdded,
}: {
  handleQuickAction: (qa: QuickAction, label?: string, size?: WidgetSize) => Promise<QuickActionResult>
  removeWidget: (widgetId: string, label?: string) => Promise<QuickActionResult>
  deviceWidgets: Widget[]
  isGenerating: boolean
  onWidgetAdded?: (widgetId: string) => void
}) {
  const [selectedSizes, setSelectedSizes] = useState<Record<string, WidgetSize>>({})
  const [feedback, setFeedback] = useState<Record<string, Feedback>>({})
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [appDeckOpen, setAppDeckOpen] = useState(false)
  const timeouts = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  useEffect(() => {
    const pending = timeouts.current
    return () => {
      Object.values(pending).forEach(clearTimeout)
    }
  }, [])

  const flash = (key: string, fb: Feedback) => {
    setFeedback(prev => ({ ...prev, [key]: fb }))
    clearTimeout(timeouts.current[key])
    timeouts.current[key] = setTimeout(
      () => {
        setFeedback(prev => {
          const next = { ...prev }
          delete next[key]
          return next
        })
      },
      fb.kind === 'error' ? 7000 : 3500,
    )
  }

  const resultToFeedback = (key: string, result: QuickActionResult, successText: string) => {
    if (result.status === 'success') flash(key, { kind: 'success', text: successText })
    else if (result.status === 'duplicate')
      flash(key, { kind: 'info', text: result.message ?? 'Já existe no device.' })
    else flash(key, { kind: 'error', text: result.message ?? 'Algo deu errado — tente de novo.' })
  }

  const handleAdd = async (item: WidgetCatalogItem) => {
    if (busyKey || isGenerating) return
    setBusyKey(item.key)
    const result = await handleQuickAction(item.quickAction, item.name, selectedSizes[item.key])
    setBusyKey(null)
    resultToFeedback(item.key, result, 'Adicionado ao device ✓')
    if (result.status === 'success' && result.widgetId) onWidgetAdded?.(result.widgetId)
  }

  const handleRemove = async (key: string, widget: Widget, fallbackName: string) => {
    if (busyKey || isGenerating) return
    setBusyKey(key)
    const result = await removeWidget(widget.id, widget.label || fallbackName)
    setBusyKey(null)
    resultToFeedback(key, result, 'Removido do device ✓')
  }

  const handleDeckAdd = async (
    qa: QuickAction,
    label: string,
    size: WidgetSize,
  ): Promise<QuickActionResult> => {
    const result = await handleQuickAction(qa, label, size)
    if (result.status === 'success') {
      flash(APP_DECK_KEY, { kind: 'success', text: `Deck "${label}" adicionado ✓` })
      if (result.widgetId) onWidgetAdded?.(result.widgetId)
    }
    return result
  }

  return (
    <section className="studio-catalog nexus-scroll" aria-labelledby="studio-catalog-title">
      <header className="studio-section-heading">
        <div>
          <h2 id="studio-catalog-title">Widgets</h2>
          <p>Escolha o tamanho antes de adicionar ao device.</p>
        </div>
      </header>

      {GROUP_ORDER.map(group => {
        const items = WIDGET_CATALOG_ITEMS.filter(item => item.group === group)
        if (items.length === 0) return null
        const meta = CATALOG_GROUP_META[group]
        return (
          <section key={group} className="studio-catalog-group" aria-labelledby={`catalog-group-${group}`}>
            <div className="studio-catalog-group__header">
              <h3 id={`catalog-group-${group}`}>{meta.label}</h3>
              <span>{meta.hint}</span>
            </div>

            <div className="studio-card-grid studio-card-grid--catalog">
              {items.map(item => {
                const defaultSize = DEFAULT_WIDGET_SIZE[item.preview.type]
                const selected = selectedSizes[item.key] ?? defaultSize
                const instances = deviceWidgets.filter(item.match)
                const installed = instances.length > 0
                const isBusy = busyKey === item.key
                const disabled = isGenerating || (busyKey !== null && !isBusy)
                const fb = feedback[item.key]
                return (
                  <article
                    key={item.key}
                    className="studio-card studio-card--catalog"
                  >
                    <div
                      className="studio-card__preview"
                      role="group"
                      aria-label={`Preview de ${item.preview.label || item.name}`}
                    >
                      <WidgetMiniature widget={item.preview} size={selected} />
                    </div>

                    <div className="studio-card__body">
                      <div className="studio-card__summary">
                        <div className="studio-card__title-row">
                          <h3>{item.name}</h3>
                          {installed && (
                            <span className="studio-card__installed">
                              {instances.length > 1 ? `${instances.length} no device` : 'no device'}
                            </span>
                          )}
                        </div>
                        <p className="studio-card__description">{item.description}</p>
                      </div>

                      <div className="studio-card__controls">
                        <div className="studio-card__sizes" aria-label={`Tamanho de ${item.name}`}>
                          {item.sizes.map(size => {
                            const isSelected = size === selected
                            const isDefault = size === defaultSize
                            return (
                              <button
                                key={size}
                                type="button"
                                onClick={() =>
                                  setSelectedSizes(prev => ({ ...prev, [item.key]: size }))
                                }
                                aria-pressed={isSelected}
                                title={
                                  isDefault ? 'Tamanho padrão' : 'Adicionar neste tamanho'
                                }
                                className="studio-size-chip"
                              >
                                {formatWidgetSize(size)}
                                {isDefault && <span className="studio-size-chip__default"> · padrão</span>}
                              </button>
                            )
                          })}
                        </div>
                        <OccupancyRail size={selected} />
                      </div>

                      <div className="studio-card__footer">
                        {!item.singleton && installed && (
                          <div className="studio-card__instances">
                            {instances.map(w => (
                              <span key={w.id} className="studio-instance-chip">
                                <span className="studio-instance-chip__label">
                                  {w.label || item.name}
                                </span>
                                <button
                                  type="button"
                                  onClick={() => handleRemove(item.key, w, item.name)}
                                  disabled={disabled || isBusy}
                                  title={`Remover ${w.label || item.name}`}
                                  className="studio-icon-button studio-icon-button--danger"
                                >
                                  ×
                                </button>
                              </span>
                            ))}
                          </div>
                        )}
                        <div className="studio-card__actions">
                          {item.singleton && installed ? (
                            <button
                              type="button"
                              onClick={() => handleRemove(item.key, instances[0], item.name)}
                              disabled={disabled || isBusy}
                              className="studio-button studio-button--danger"
                            >
                              {isBusy ? 'Removendo…' : 'Remover'}
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handleAdd(item)}
                              disabled={disabled || isBusy}
                              className="studio-button"
                            >
                              {isBusy ? 'Adicionando…' : 'Adicionar ao device'}
                            </button>
                          )}

                          <span
                            className="studio-card__feedback"
                            data-kind={fb?.kind ?? 'empty'}
                            aria-live="polite"
                          >
                            {fb ? (fb.kind === 'error' ? `✗ ${fb.text}` : fb.text) : '•'}
                          </span>
                        </div>
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          </section>
        )
      })}

      {/* Deck de Programas — pertence a Controles, mas é um fluxo à parte (Tier 2) */}
        <article
          className="studio-card studio-card--catalog studio-card--app-deck"
        >
        <div
          className="studio-card__preview"
          role="group"
          aria-label="Preview de Deck de Programas"
        >
          <WidgetMiniature widget={APP_DECK_PREVIEW} size="large" />
        </div>
        <div className="studio-card__body">
          <div className="studio-card__summary">
            <div className="studio-card__title-row">
              <h3>Deck de Programas</h3>
              <span className="studio-card__installed studio-card__installed--muted">
                Tier 2
              </span>
            </div>
            <p className="studio-card__description">
              Monte um deck com os programas instalados no PC — cada botão abre o app de verdade
              (catálogo curado do Windows, sem comando inventado). O deck criado aparece em “Deck
              de Botões”.
            </p>
          </div>
          <div className="studio-card__controls">
            <OccupancyRail size="large" />
          </div>
          <div className="studio-card__footer">
            <div className="studio-card__actions">
              <button
                type="button"
                onClick={() => setAppDeckOpen(true)}
                disabled={isGenerating || busyKey !== null}
                className="studio-button"
              >
                Escolher programas
              </button>
              <span
                className="studio-card__feedback"
                data-kind={feedback[APP_DECK_KEY]?.kind ?? 'empty'}
                aria-live="polite"
              >
                {feedback[APP_DECK_KEY]?.text ?? '•'}
              </span>
            </div>
          </div>
        </div>
      </article>

      {appDeckOpen && (
        <AppDeckModal
          onClose={() => setAppDeckOpen(false)}
          onAdd={handleDeckAdd}
          isGenerating={isGenerating}
        />
      )}
    </section>
  )
}
