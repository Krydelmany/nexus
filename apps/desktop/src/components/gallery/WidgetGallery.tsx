import { useEffect, useMemo, useRef, useState } from 'react'
import { DEFAULT_WIDGET_SIZE } from 'shared-types'
import type { Widget, WidgetSize } from 'shared-types'
import type { QuickAction, QuickActionResult } from '../../types/desktop'
import { WidgetMiniature } from '../widgets/DeviceMiniature'
import { AppDeckModal } from './AppDeckModal'
import {
  CATALOG_GROUP_META,
  WIDGET_CATALOG_ITEMS,
  matchesCatalogQuery,
  normalizeSearchText,
  type WidgetCatalogGroup,
  type WidgetCatalogItem,
} from '../widget-studio/widgetCatalog'
import { SizeFootprintPicker } from '../widget-studio/SizeFootprintPicker'
import { WIDGET_SIZE_LABELS } from '../widget-studio/widgetCatalog'
import { scheduleRemoveConfirmation } from '../widget-studio/widgetInspectorState'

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

const GROUP_ORDER: WidgetCatalogGroup[] = ['essentials', 'data', 'controls']

const APP_DECK_KEY = 'app-deck'

type Feedback = { kind: 'success' | 'error' | 'info'; text: string }

/**
 * Biblioteca do estúdio: rail estreita com busca, grupos colapsáveis e uma linha
 * por widget. A ação primária é "Adicionar"; o tamanho é escolhido na própria
 * linha (pegadas da grade) e o preview mostra o resultado naquele tamanho.
 */
export function WidgetGallery({
  handleQuickAction,
  removeWidget,
  deviceWidgets,
  isGenerating,
  onWidgetAdded,
  onSelectWidget,
}: {
  handleQuickAction: (qa: QuickAction, label?: string, size?: WidgetSize) => Promise<QuickActionResult>
  removeWidget: (widgetId: string, label?: string) => Promise<QuickActionResult>
  deviceWidgets: Widget[]
  isGenerating: boolean
  onWidgetAdded?: (widgetId: string) => void
  onSelectWidget?: (widgetId: string) => void
}) {
  const [query, setQuery] = useState('')
  const [selectedSizes, setSelectedSizes] = useState<Record<string, WidgetSize>>({})
  const [feedback, setFeedback] = useState<Record<string, Feedback>>({})
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [appDeckOpen, setAppDeckOpen] = useState(false)
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})
  const [sizesOpen, setSizesOpen] = useState<Record<string, boolean>>({})
  const [removeConfirmKey, setRemoveConfirmKey] = useState<string | null>(null)
  const timeouts = useRef<Record<string, ReturnType<typeof setTimeout>>>({})
  const removeConfirmTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    const pending = timeouts.current
    return () => {
      Object.values(pending).forEach(clearTimeout)
      if (removeConfirmTimer.current) clearTimeout(removeConfirmTimer.current)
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

  const normalizedQuery = normalizeSearchText(query)
  const matches = (item: WidgetCatalogItem) => matchesCatalogQuery(
    item,
    CATALOG_GROUP_META[item.group].label,
    normalizedQuery,
  )
  // O Deck de Programas pertence a Controles; entra na busca pelos termos dele.
  const APP_DECK_SEARCH_TEXT = 'deck de programas apps atalhos abrir aplicativo'
  const appDeckVisible = !normalizedQuery
    || normalizedQuery.split(' ').every(term => term === '' || APP_DECK_SEARCH_TEXT.includes(term))
  const visibleGroups = useMemo(
    () => GROUP_ORDER
      .map(group => ({ group, items: WIDGET_CATALOG_ITEMS.filter(item => item.group === group && matches(item)) }))
      .filter(entry => entry.items.length > 0 || (entry.group === 'controls' && appDeckVisible)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [normalizedQuery, appDeckVisible],
  )
  const totalVisible = visibleGroups.reduce((sum, entry) => sum + entry.items.length, 0)
    + (visibleGroups.some(entry => entry.group === 'controls') && appDeckVisible ? 1 : 0)

  const handleAdd = async (item: WidgetCatalogItem) => {
    if (busyKey || isGenerating) return
    setBusyKey(item.key)
    const result = await handleQuickAction(item.quickAction, item.name, selectedSizes[item.key])
    setBusyKey(null)
    resultToFeedback(item.key, result, 'Adicionado ✓')
    if (result.status === 'success' && result.widgetId) onWidgetAdded?.(result.widgetId)
  }

  const handleRemove = async (key: string, widget: Widget, fallbackName: string) => {
    if (busyKey || isGenerating) return
    // Primeiro clique arma a confirmação; o segundo executa — mesmo padrão do
    // inspetor e da biblioteca de skins. Expira sozinho para não ficar armado.
    if (removeConfirmKey !== key) {
      if (removeConfirmTimer.current) clearTimeout(removeConfirmTimer.current)
      setRemoveConfirmKey(key)
      removeConfirmTimer.current = scheduleRemoveConfirmation(() => {
        setRemoveConfirmKey(current => (current === key ? null : current))
      })
      return
    }

    if (removeConfirmTimer.current) clearTimeout(removeConfirmTimer.current)
    removeConfirmTimer.current = null
    setRemoveConfirmKey(null)
    setBusyKey(key)
    const result = await removeWidget(widget.id, widget.label || fallbackName)
    setBusyKey(null)
    resultToFeedback(key, result, 'Removido ✓')
  }

  const handleDeckAdd = async (qa: QuickAction, label: string, size: WidgetSize): Promise<QuickActionResult> => {
    const result = await handleQuickAction(qa, label, size)
    if (result.status === 'success') {
      flash(APP_DECK_KEY, { kind: 'success', text: `Deck "${label}" adicionado ✓` })
      if (result.widgetId) onWidgetAdded?.(result.widgetId)
    }
    return result
  }

  const renderItem = (item: WidgetCatalogItem) => {
    const defaultSize = DEFAULT_WIDGET_SIZE[item.preview.type]
    const selected = selectedSizes[item.key] ?? defaultSize
    const instances = deviceWidgets.filter(item.match)
    const installed = instances.length > 0
    const isBusy = busyKey === item.key
    const disabled = isGenerating || (busyKey !== null && !isBusy)
    const fb = feedback[item.key]
    const sizesOpenForItem = sizesOpen[item.key] ?? false

    return (
      <li key={item.key} className="studio-lib__item" data-installed={installed || undefined}>
        <div className="studio-lib__preview" aria-hidden="true">
          <WidgetMiniature widget={item.preview} size={selected} />
        </div>

        <div className="studio-lib__main">
          <div className="studio-lib__head">
            <h4>{item.name}</h4>
            {installed ? (() => {
              const instance = instances[0]
              const customLabel = instance.label && instance.label !== item.name ? instance.label : null
  return (
                <span className="studio-lib__installed" title="Ir para o widget no painel">
                  <button
                    type="button"
                    onClick={() => onSelectWidget?.(instance.id)}
                    disabled={!onSelectWidget}
                  >
                    {`${customLabel ? `${customLabel} · ` : 'no device · '}${WIDGET_SIZE_LABELS[instance.size ?? defaultSize] ?? ''}`}
                  </button>
                </span>
              )
            })() : null}
          </div>
          <p className="studio-lib__desc">{item.description}</p>

          <div className="studio-lib__actions">
            <button
              type="button"
              className="studio-button"
              onClick={() => void handleAdd(item)}
              disabled={disabled || isBusy}
            >
              {isBusy ? 'Adicionando…' : installed && !item.singleton ? 'Adicionar' : 'Adicionar'}
            </button>
            <button
              type="button"
              className="studio-button studio-button--ghost studio-lib__sizes-toggle"
              aria-expanded={sizesOpenForItem}
              aria-label={`Tamanhos de ${item.name} (${item.sizes.length})`}
              onClick={() => setSizesOpen(prev => ({ ...prev, [item.key]: !sizesOpenForItem }))}
              disabled={disabled}
            >
              <span className="studio-lib__sizes-label">{`Tamanhos · ${WIDGET_SIZE_LABELS[selected]}`}</span>
              <svg
                className="studio-lib__chevron"
                data-open={sizesOpenForItem}
                width="10"
                height="10"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.4"
                aria-hidden="true"
              >
                <path d="M6 9l6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
            {item.singleton && installed && (
              <button
                type="button"
                className="studio-button studio-button--danger"
                data-armed={removeConfirmKey === item.key || undefined}
                onClick={() => void handleRemove(item.key, instances[0], item.name)}
                disabled={disabled || isBusy}
              >
                {isBusy
                  ? 'Removendo…'
                  : removeConfirmKey === item.key
                    ? 'Confirmar remoção'
                    : 'Remover'}
              </button>
            )}
          </div>

          {removeConfirmKey === item.key && (
            <p className="studio-lib__remove-note">
              Remove o widget do device. Esta ação não pode ser desfeita.
            </p>
          )}

          <div className="studio-lib__sizes-panel" data-open={sizesOpenForItem}>
            <div>
              <SizeFootprintPicker
                sizes={item.sizes}
                selected={selected}
                defaultSize={defaultSize}
                onSelect={size => setSelectedSizes(prev => ({ ...prev, [item.key]: size }))}
                disabled={disabled}
                label={`Tamanho de ${item.name}`}
                compact
              />
            </div>
          </div>

          {!sizesOpenForItem && !installed && (
            <p className="studio-lib__hint">Abrir tamanhos · {item.sizes.length} presets</p>
          )}
          <span className="studio-lib__feedback" data-kind={fb?.kind ?? 'empty'} aria-live="polite">
            {fb ? (fb.kind === 'error' ? `✗ ${fb.text}` : fb.text) : ''}
          </span>
        </div>
      </li>
    )
  }

  const renderAppDeckRow = () => (
    <li key={APP_DECK_KEY} className="studio-lib__item">
      <div className="studio-lib__preview" aria-hidden="true">
        <WidgetMiniature widget={APP_DECK_PREVIEW} size="large" />
      </div>
      <div className="studio-lib__main">
        <div className="studio-lib__head">
          <h4>Deck de Programas</h4>
          <span className="studio-lib__badge">Apps do PC</span>
        </div>
        <p className="studio-lib__desc">
          Atalhos para os programas instalados: cada botão abre o app de verdade.
        </p>
        <div className="studio-lib__actions">
          <button
            type="button"
            className="studio-button"
            onClick={() => setAppDeckOpen(true)}
            disabled={isGenerating || busyKey !== null}
          >
            Escolher programas
          </button>
        </div>
        <span
          className="studio-lib__feedback"
          data-kind={feedback[APP_DECK_KEY]?.kind ?? 'empty'}
          aria-live="polite"
        >
          {feedback[APP_DECK_KEY]?.text ?? ''}
        </span>
      </div>
    </li>
  )

  return (
    <section className="studio-lib" aria-labelledby="studio-library-title">
      <header className="studio-lib__head">
        <h2 id="studio-library-title">Biblioteca</h2>
        <input
          type="search"
          value={query}
          placeholder="Buscar… ex.: música, foco, clima"
          aria-label="Buscar widget na biblioteca"
          onChange={event => setQuery(event.target.value)}
        />
      </header>

      {totalVisible === 0 && (
        <p className="studio-lib__empty">Nada encontrado para “{query}”. Tente outro termo.</p>
      )}

      {visibleGroups.map(({ group, items }) => {
        const meta = CATALOG_GROUP_META[group]
        const isCollapsed = collapsed[group] ?? false
        return (
          <section key={group} className="studio-lib__group">
            <h3>
              <button
                type="button"
                aria-expanded={!isCollapsed}
                onClick={() => setCollapsed(prev => ({ ...prev, [group]: !isCollapsed }))}
              >
                <span>{meta.label}</span>
                <em>{items.length + (group === 'controls' && appDeckVisible ? 1 : 0)}</em>
                <svg
                  className="studio-lib__chevron"
                  data-open={!isCollapsed}
                  width="10"
                  height="10"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.4"
                  aria-hidden="true"
                >
                  <path d="M6 9l6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </button>
            </h3>
            <div className="studio-lib__group-body" data-open={!isCollapsed} aria-hidden={isCollapsed || undefined}>
              <div>
                <p className="studio-lib__group-hint">{meta.hint}</p>
                <ul className="studio-lib__list">
                  {items.map(renderItem)}
                  {group === 'controls' && appDeckVisible ? renderAppDeckRow() : null}
                </ul>
              </div>
            </div>
          </section>
        )
      })}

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
