import { useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import type { Widget, WidgetSize } from 'shared-types'
import { DEFAULT_WIDGET_SIZE } from 'shared-types'
import type { QuickAction, QuickActionResult } from '../../types/desktop'
import { WidgetMiniature } from '../widgets/DeviceMiniature'
import { AppDeckModal } from './AppDeckModal'
import { formatWidgetSize, WIDGET_CATALOG_ITEMS, type WidgetCatalogItem } from '../widget-studio/widgetCatalog'

/**
 * WidgetGallery — catálogo embutido dos widgets pré-prontos.
 *
 * Cada card mostra um preview com dados de amostra (reusa DeviceWidget, o mesmo
 * espelho visual do RightPanel), chips de tamanho SELECIONÁVEIS (o padrão vem de
 * DEFAULT_WIDGET_SIZE — fonte única em shared-types) e o estado real no device:
 *   - singleton (media/timer/pomodoro/system): instalado → "Remover do device";
 *   - multi-instância (clima/indicadores/lembretes/decks): adicionar sempre
 *     disponível + chips por instância com remoção individual.
 * Todo resultado (sucesso/duplicado/erro) aparece in-place no card — o chat
 * continua registrando a operação, mas a página não depende dele.
 * O card "Deck de Programas" abre o AppDeckModal (catálogo Tier 2 via /api/apps).
 */

// Preview do card "Deck de Programas" — só amostra visual, o deck real nasce no modal.
const APP_DECK_PREVIEW: Widget = {
  id: 'gallery-app-deck', type: 'button_grid', label: 'Programas', columns: 3,
  buttons: [
    { label: 'Spotify', icon: '🎵', action: { command: 'app.open' } },
    { label: 'Discord', icon: '💬', action: { command: 'app.open' } },
    { label: 'Navegador', icon: '🌐', action: { command: 'app.open' } },
  ],
}
const APP_DECK_KEY = 'app-deck'

type Feedback = { kind: 'success' | 'error' | 'info'; text: string }

export function WidgetGallery({ handleQuickAction, removeWidget, deviceWidgets, isGenerating }: {
  handleQuickAction: (qa: QuickAction, label?: string, size?: WidgetSize) => Promise<QuickActionResult>
  removeWidget: (widgetId: string, label?: string) => Promise<QuickActionResult>
  deviceWidgets: Widget[]
  isGenerating: boolean
}) {
  const [selectedSizes, setSelectedSizes] = useState<Record<string, WidgetSize>>({})
  const [feedback, setFeedback] = useState<Record<string, Feedback>>({})
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [appDeckOpen, setAppDeckOpen] = useState(false)
  const timeouts = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  useEffect(() => {
    const pending = timeouts.current
    return () => { Object.values(pending).forEach(clearTimeout) }
  }, [])

  const flash = (key: string, fb: Feedback) => {
    setFeedback(prev => ({ ...prev, [key]: fb }))
    clearTimeout(timeouts.current[key])
    // Erros ficam mais tempo na tela; sucesso/info somem sozinhos.
    timeouts.current[key] = setTimeout(() => {
      setFeedback(prev => {
        const next = { ...prev }
        delete next[key]
        return next
      })
    }, fb.kind === 'error' ? 7000 : 3500)
  }

  const resultToFeedback = (key: string, result: QuickActionResult, successText: string) => {
    if (result.status === 'success') flash(key, { kind: 'success', text: successText })
    else if (result.status === 'duplicate') flash(key, { kind: 'info', text: result.message ?? 'Já existe no device.' })
    else flash(key, { kind: 'error', text: result.message ?? 'Algo deu errado — tente de novo.' })
  }

  const handleAdd = async (item: WidgetCatalogItem) => {
    if (busyKey || isGenerating) return
    setBusyKey(item.key)
    const result = await handleQuickAction(item.quickAction, item.name, selectedSizes[item.key])
    setBusyKey(null)
    resultToFeedback(item.key, result, 'Adicionado ao device ✓')
  }

  const handleRemove = async (key: string, widget: Widget, fallbackName: string) => {
    if (busyKey || isGenerating) return
    setBusyKey(key)
    const result = await removeWidget(widget.id, widget.label || fallbackName)
    setBusyKey(null)
    resultToFeedback(key, result, 'Removido do device ✓')
  }

  const handleDeckAdd = async (qa: QuickAction, label: string, size: WidgetSize): Promise<QuickActionResult> => {
    const result = await handleQuickAction(qa, label, size)
    if (result.status === 'success') flash(APP_DECK_KEY, { kind: 'success', text: `Deck "${label}" adicionado ✓` })
    return result
  }

  return (
    <section className="studio-catalog nexus-scroll" aria-labelledby="studio-catalog-title">
      <header className="studio-section-heading">
        <div>
          <span className="widget-studio__eyebrow">Componentes validados</span>
          <h2 id="studio-catalog-title">Adicionar componentes nativos</h2>
          <p>Escolha o tamanho antes de adicionar. Variações de conteúdo continuam no Assistente.</p>
        </div>
      </header>

      <div className="studio-card-grid studio-card-grid--catalog">
        {WIDGET_CATALOG_ITEMS.map((item, i) => {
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
              style={{ '--studio-card-delay': `${Math.min(i, 8) * 45}ms` } as CSSProperties}
            >
              {/* Preview em miniatura fiel (px reais do device × scale) — muda
                  junto com o chip de tamanho selecionado */}
              <div
                className="studio-card__preview"
                role="group"
                aria-label={`Preview de ${item.preview.label || item.name}`}
              >
                <WidgetMiniature widget={item.preview} size={selected} />
              </div>

              {/* Nome + estado no device + descrição */}
              <div className="studio-card__body">
                <div>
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

                {/* Tamanhos selecionáveis (o padrão vem marcado) */}
                <div className="studio-card__sizes">
                  {item.sizes.map(size => {
                    const isSelected = size === selected
                    const isDefault = size === defaultSize
                    return (
                      <button
                        key={size}
                        onClick={() => setSelectedSizes(prev => ({ ...prev, [item.key]: size }))}
                        aria-pressed={isSelected}
                        title={isDefault ? 'Tamanho padrão' : 'Adicionar neste tamanho'}
                        className="studio-size-chip"
                      >
                        {formatWidgetSize(size)}{isDefault ? ' · padrão' : ''}
                      </button>
                    )
                  })}
                </div>

                {/* Instâncias no device (multi-instância) — remoção individual */}
                {!item.singleton && installed && (
                  <div className="studio-card__instances">
                    {instances.map(w => (
                      <span key={w.id} className="studio-instance-chip">
                        <span className="studio-instance-chip__label">
                          {w.label || item.name}
                        </span>
                        <button
                          onClick={() => handleRemove(item.key, w, item.name)}
                          disabled={disabled || isBusy}
                          title="Remover do device"
                          className="studio-icon-button studio-icon-button--danger"
                        >
                          ×
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                {/* Ação principal: singleton instalado remove; o resto adiciona */}
                <div className="studio-card__actions">
                  {item.singleton && installed ? (
                    <button
                      onClick={() => handleRemove(item.key, instances[0], item.name)}
                      disabled={disabled || isBusy}
                      className="studio-button studio-button--danger"
                    >
                      {isBusy ? 'Removendo…' : '− Remover do device'}
                    </button>
                  ) : (
                    <button
                      onClick={() => handleAdd(item)}
                      disabled={disabled || isBusy}
                      className="studio-button"
                    >
                      {isBusy ? 'Adicionando…' : `+ Adicionar (${formatWidgetSize(selected).split(' ')[0]})`}
                    </button>
                  )}

                  {/* Feedback in-place — altura reservada p/ não pular o layout */}
                  <span className="studio-card__feedback" data-kind={fb?.kind ?? 'empty'} aria-live="polite">
                    {fb ? (fb.kind === 'error' ? `✗ ${fb.text}` : fb.text) : '•'}
                  </span>
                </div>
              </div>
            </article>
          )
        })}

        {/* Card especial: Deck de Programas (Tier 2 — catálogo real de apps) */}
        <article
          className="studio-card studio-card--catalog"
          style={{ '--studio-card-delay': `${Math.min(WIDGET_CATALOG_ITEMS.length, 8) * 45}ms` } as CSSProperties}
        >
          <div className="studio-card__preview" role="group" aria-label="Preview de Deck de Programas">
            <WidgetMiniature widget={APP_DECK_PREVIEW} size="large" />
          </div>
          <div className="studio-card__body">
            <div>
              <div className="studio-card__title-row">
                <h3>Deck de Programas</h3>
              </div>
              <p className="studio-card__description">
                Monte um deck com os programas instalados no PC — cada botão abre o app de verdade
                (catálogo curado do Windows, sem comando inventado). O deck criado aparece em "Deck de Botões".
              </p>
            </div>
            <div className="studio-card__actions">
              <button
                onClick={() => setAppDeckOpen(true)}
                disabled={isGenerating || busyKey !== null}
                className="studio-button"
              >
                Escolher programas…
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
        </article>
      </div>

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
