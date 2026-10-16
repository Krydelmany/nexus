import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import type { Widget } from 'shared-types'
import type { QuickActionResult } from '../../types/desktop'
import { buildSkinSrcDoc, previewHeight, sampleMessage, PREVIEW_W } from '../../utils/skinPreview'
import { Notice } from '../shared/Notice'
import { Skeleton, SkeletonRegion } from '../shared/Skeleton'
import { SkinDetailDialog } from '../widget-studio/SkinDetailDialog'
import {
  requestApplySkin,
  requestClearSkin,
  requestDeleteSkin,
  requestSkinDetail,
  requestSkinLibrary,
} from '../widget-studio/widgetStudioApi'
import { filterSkins, isSkinnableWidget } from '../widget-studio/widgetStudioState'
import type { SkinFilterKey, SkinMeta } from '../widget-studio/widgetStudioState'
import { WIDGET_TYPE_LABELS } from '../widget-studio/widgetCatalog'
import { INITIAL_SKIN_LIBRARY_STATE, skinLibraryReducer } from './skinLibraryState'
import type { SkinLibraryState } from './skinLibraryState'
import {
  runApplySkinOperation,
  runClearSkinOperation,
  runDeleteSkinOperation,
} from './skinLibraryOperations'

const TYPE_LABEL = WIDGET_TYPE_LABELS

type OperationFeedback = { kind: 'success' | 'error'; message: string }

function feedbackFromSkinOperation(result: QuickActionResult | import('./skinLibraryOperations').SkinOperationResult): OperationFeedback {
  const ok = 'status' in result ? result.status === 'success' : result.ok
  return {
    kind: ok ? 'success' : 'error',
    message: result.message ?? 'Não foi possível concluir a alteração.',
  }
}

export interface SkinsGalleryProps {
  deviceWidgets: Widget[]
  targetWidget: Widget | null
  reloadToken: number
  onOpenDevice: () => void
  onSelectTarget?: (widgetId: string | null) => void
  applySkin?: (skinId: string, widgetId: string) => Promise<QuickActionResult>
  clearSkin?: (widgetId: string) => Promise<QuickActionResult>
  onMutationConfirmed: (widgetId: string) => void
  /** Mostra no palco o widget alvo com a skin sob o ponteiro (null = parar). */
  onPreviewSkin?: (preview: { widgetId: string; html: string; name: string } | null) => void
}

export interface SkinsGalleryViewProps {
  state: SkinLibraryState
  deviceWidgets: Widget[]
  targetWidget: Widget | null
  filter: SkinFilterKey
  busyOperationKeys: ReadonlySet<string>
  deleteConfirmSkinId: string | null
  selectedSkinId: string | null
  feedbackByOperationKey: Record<string, OperationFeedback>
  onFilterChange: (filter: SkinFilterKey) => void
  onApply: (skin: SkinMeta) => void
  onDelete: (skin: SkinMeta) => void
  onOpenDetail: (skin: SkinMeta, trigger: HTMLButtonElement) => void
  onClearTargetSkin: () => void
  onOpenDevice: () => void
  onSelectTarget?: (widgetId: string | null) => void
  onLoadSkinPreview?: (skinId: string) => void
  onPreview?: (skin: SkinMeta | null) => void
  onRetry: () => void
}

function widgetLabel(widget: Widget): string {
  return widget.label?.trim() || widget.id
}

function widgetHasSkin(widget: Widget | null): boolean {
  return Boolean(widget && '_skin_html' in widget && typeof widget._skin_html === 'string' && widget._skin_html)
}

function formatDate(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.valueOf())
    ? iso
    : date.toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', year: 'numeric' })
}

function SkinPreview({ html, widgetType }: { html: string; widgetType: SkinMeta['widget_type'] }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [scale, setScale] = useState(1)
  const [ready, setReady] = useState(false)
  const [visible, setVisible] = useState(true)
  const height = previewHeight(widgetType)

  useEffect(() => {
    const element = containerRef.current
    if (!element) return
    // Guarda width > 0: com content-visibility: auto no .skin-card, o conteúdo
    // pulado não tem layout e clientWidth pode vir 0 — o que zeraria a escala e
    // colapsaria a altura do preview (height * scale).
    const observer = new ResizeObserver(() => {
      const width = element.clientWidth
      if (width > 0) setScale(width / PREVIEW_W)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    const element = containerRef.current
    if (!element) return
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { threshold: 0.1 })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (!ready || !visible || document.hidden) return
    const start = performance.now()
    const send = () => iframeRef.current?.contentWindow?.postMessage(
      sampleMessage(widgetType, performance.now() - start),
      '*',
    )
    send()
    const interval = setInterval(send, 500)
    return () => clearInterval(interval)
  }, [ready, visible, widgetType])

  return (
    <div ref={containerRef} className="skin-card__preview-frame" style={{ height: height * scale }}>
      <iframe
        ref={iframeRef}
        srcDoc={buildSkinSrcDoc(html, PREVIEW_W, height)}
        onLoad={() => setReady(true)}
        loading="lazy"
        sandbox="allow-scripts"
        width={PREVIEW_W}
        height={height}
        title="Preview da skin"
        style={{ transform: `scale(${scale})` }}
      />
    </div>
  )
}

function DeferredSkinPreview({
  skin,
  html,
  loadError,
  onVisible,
}: {
  skin: SkinMeta
  html: string | undefined
  loadError?: string
  onVisible: (skinId: string) => void
}) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const element = ref.current
    if (!element || html || loadError) return
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return
      onVisible(skin.id)
      observer.disconnect()
    }, { rootMargin: '240px 0px' })
    observer.observe(element)
    return () => observer.disconnect()
  }, [html, loadError, onVisible, skin.id])

  return (
    <div ref={ref} className="skin-card__deferred-preview">
      {html ? (
        <SkinPreview html={html} widgetType={skin.widget_type} />
      ) : loadError ? (
        <span className="skin-card__preview-missing" role="status">Preview indisponível. Abra para tentar novamente.</span>
      ) : (
        <SkeletonRegion label="Carregando preview">
          <Skeleton width="100%" height={96} radius={8} />
        </SkeletonRegion>
      )}
    </div>
  )
}

export function SkinsGalleryView({
  state,
  deviceWidgets,
  targetWidget,
  filter,
  busyOperationKeys,
  deleteConfirmSkinId,
  selectedSkinId,
  feedbackByOperationKey,
  onFilterChange,
  onApply,
  onDelete,
  onOpenDetail,
  onClearTargetSkin,
  onOpenDevice,
  onSelectTarget,
  onLoadSkinPreview = () => undefined,
  onPreview,
  onRetry,
}: SkinsGalleryViewProps) {
  const targetIsSkinnable = isSkinnableWidget(targetWidget)
  const visibleSkins = filterSkins(state.skins, targetWidget, filter)
  const targetLabel = targetWidget ? widgetLabel(targetWidget) : null
  const clearOperationKey = targetWidget ? `clear:${targetWidget.id}` : null
  const clearFeedback = clearOperationKey ? feedbackByOperationKey[clearOperationKey] : undefined
  const skinnableWidgets = deviceWidgets.filter(isSkinnableWidget)
  const showTargetChips = skinnableWidgets.length > 0 && Boolean(onSelectTarget)

  return (
    <div className="studio-skins nexus-scroll">
      <header className="studio-section-heading studio-skins__heading">
        <div>
          <h2>Skins</h2>
          <p>Escolha uma aparência compatível para o widget selecionado.</p>
        </div>
        {state.refreshing && <span className="studio-skins__refreshing">Atualizando…</span>}
      </header>

      {/* O target classifica o que é "compatível", então os filtros vivem dentro
          dele: um segmentado com os três estados reais (compatíveis, todas e o
          tipo do alvo). Sem contagens — o número vive na grade de cards. */}
      <section className="studio-skins__target" aria-label="Alvo da skin">
        <div className="studio-skins__target-summary">
          <span>Aplicar em</span>
          {/* Com os chips à vista o nome do alvo já está marcado neles; repetir aqui só truncava. */}
          {!showTargetChips && <strong>{targetIsSkinnable && targetWidget ? targetLabel : 'Nenhum widget'}</strong>}
          <small>
            {targetIsSkinnable && targetWidget
              ? `${TYPE_LABEL[targetWidget.type as SkinMeta['widget_type']]} · instância ${targetWidget.id.slice(0, 8)}`
              : targetWidget
                // Widget selecionado no palco, mas sem suporte a skin: o select
                // lista só tipos skináveis, então o resumo precisa dizer o porquê.
                ? `"${widgetLabel(targetWidget)}" não aceita skin. Escolha uma instância abaixo.`
                : skinnableWidgets.length === 0
                  ? 'Nenhum widget com skin no dispositivo. Adicione Mídia, Monitor ou Deck no catálogo.'
                  : 'Selecione a instância abaixo ou no device.'}
          </small>
          {/* Todos os widgets que aceitam skin, à vista: trocar de alvo é um toque, sem abrir
              lista. (O <select> nativo abria a paleta do SO, fora do tema.) */}
          {showTargetChips && (
            <div className="studio-skins__targets" role="radiogroup" aria-label="Escolher widget alvo">
              {skinnableWidgets.map(widget => (
                <button
                  key={widget.id}
                  type="button"
                  role="radio"
                  aria-checked={targetWidget?.id === widget.id}
                  className="studio-skins__target-chip"
                  onClick={() => onSelectTarget?.(widget.id)}
                >
                  {widgetLabel(widget)}
                  <small>{TYPE_LABEL[widget.type as SkinMeta['widget_type']]}</small>
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="studio-skins__target-actions">
          {/* Com alvo, o tipo já está fixado: bastam "Compatíveis" e "Todas".
              Sem alvo, o tipo é a única forma de navegar — aí ele aparece. */}
          <nav className="studio-skins__filters" aria-label="Filtrar skins">
            {targetIsSkinnable && targetWidget ? (
              <>
                <button type="button" aria-pressed={filter === 'compatible'} onClick={() => onFilterChange('compatible')}>
                  Compatíveis
                </button>
                <button type="button" aria-pressed={filter === 'all'} onClick={() => onFilterChange('all')}>
                  Todas
                </button>
              </>
            ) : (
              <>
                <button type="button" aria-pressed={filter === 'all'} onClick={() => onFilterChange('all')}>
                  Todas
                </button>
                {(['media_player', 'system_monitor', 'button_grid'] as const).map(type => (
                  <button key={type} type="button" aria-pressed={filter === type} onClick={() => onFilterChange(type)}>
                    {TYPE_LABEL[type]}
                  </button>
                ))}
              </>
            )}
          </nav>
          {/* Mostrar só quando há algo a restaurar: um botão cinza permanente
              sugere uma ação que não existe. */}
          {targetIsSkinnable && widgetHasSkin(targetWidget) && (
            <button
              type="button"
              className="studio-button studio-button--ghost"
              disabled={busyOperationKeys.has(clearOperationKey ?? '')}
              onClick={onClearTargetSkin}
            >
              {busyOperationKeys.has(clearOperationKey ?? '') ? 'Restaurando…' : 'Restaurar nativo'}
            </button>
          )}
        </div>
        {clearFeedback && <Notice kind={clearFeedback.kind} compact>{clearFeedback.message}</Notice>}
      </section>

      {state.refreshError && (
        <div className="studio-skins__notice" role="status">
          <span>{state.refreshError}</span>
          <button type="button" className="nx-btn nx-btn--soft" onClick={onRetry}>Tentar novamente</button>
        </div>
      )}

      {state.phase === 'loading' ? (
        <SkeletonRegion label="Carregando skins">
          <div className="studio-card-grid studio-card-grid--skins">
            {[0, 1, 2].map(index => (
              <div key={index} className="studio-card skin-card" style={{ padding: 10, gap: 10, display: 'flex', flexDirection: 'column' }}>
                <Skeleton width="100%" height={96} radius={8} />
                <Skeleton width="58%" height={14} />
                <Skeleton width="38%" height={11} />
                <Skeleton width="100%" height={34} radius={10} />
              </div>
            ))}
          </div>
        </SkeletonRegion>
      ) : state.phase === 'error' ? (
        <div className="studio-skins__state" role="alert">
          <strong>Não foi possível carregar a biblioteca.</strong>
          <span>Confira a conexão com o Nexus Core e tente novamente.</span>
          <button type="button" className="studio-button" onClick={onRetry}>Tentar novamente</button>
        </div>
      ) : state.skins.length === 0 ? (
        <div className="studio-skins__state">
          <strong>Sua biblioteca ainda está vazia.</strong>
          <span>Abra um widget ativo para criar ou salvar sua primeira skin.</span>
          <button type="button" className="studio-button" onClick={onOpenDevice}>Ver widgets ativos</button>
        </div>
      ) : visibleSkins.length === 0 ? (
        <div className="studio-skins__state">
          <strong>Nenhuma skin compatível com este widget.</strong>
          <button type="button" className="studio-button" onClick={() => onFilterChange('all')}>
            Ver toda a biblioteca
          </button>
        </div>
      ) : (
        <div className="studio-card-grid studio-card-grid--skins">
          {visibleSkins.map((skin, index) => {
            const compatible = Boolean(targetIsSkinnable && targetWidget?.type === skin.widget_type)
            const applyOperationKey = targetWidget ? `apply:${targetWidget.id}:${skin.id}` : null
            const deleteOperationKey = `delete:${skin.id}`
            const feedback = (applyOperationKey && feedbackByOperationKey[applyOperationKey])
              || feedbackByOperationKey[deleteOperationKey]
            const applyLabel = !targetWidget
              ? 'Selecione um widget para aplicar'
              : compatible
                ? `Aplicar em ${targetLabel}`
                : 'Tipo incompatível'
            return (
              <article
                key={skin.id}
                className="studio-card skin-card"
                data-selected={selectedSkinId === skin.id}
                onMouseEnter={() => { if (compatible) onPreview?.(skin) }}
                onMouseLeave={() => onPreview?.(null)}
                onFocus={() => { if (compatible) onPreview?.(skin) }}
                onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) onPreview?.(null) }}
                style={{ '--studio-card-delay': `${Math.min(index, 8) * 45}ms` } as React.CSSProperties}
              >
                <button
                  type="button"
                  className="skin-card__detail-trigger"
                  aria-label={`Ver detalhes de ${skin.name}`}
                  onClick={event => onOpenDetail(skin, event.currentTarget)}
                >
                    <DeferredSkinPreview
                      skin={skin}
                      html={state.htmls[skin.id]}
                      loadError={state.previewErrors[skin.id]}
                      onVisible={onLoadSkinPreview}
                    />
                </button>
                <div className="skin-card__body">
                  <div className="skin-card__title-row">
                    <h3>{skin.name}</h3>
                    <span>{TYPE_LABEL[skin.widget_type]}</span>
                  </div>
                  <p className="skin-card__meta">
                    {formatDate(skin.created_at)} · {(skin.html_length / 1024).toFixed(1)} KB
                  </p>
                  <div className="skin-card__actions">
                    <button
                      type="button"
                      className="studio-button"
                      disabled={!compatible || busyOperationKeys.has(applyOperationKey ?? '') || busyOperationKeys.has(deleteOperationKey)}
                      title={applyLabel}
                      onClick={() => onApply(skin)}
                    >
                      {busyOperationKeys.has(applyOperationKey ?? '') ? 'Aplicando…' : applyLabel}
                    </button>
                  </div>
                  {/* Excluir fica no rodapé, longe do Aplicar: era a mesma linha
                      e o mesmo peso, a um clique de distância de uma ação destrutiva. */}
                  <div className="skin-card__footer">
                    <button
                      type="button"
                      className="skin-card__delete"
                      data-armed={deleteConfirmSkinId === skin.id || undefined}
                      disabled={busyOperationKeys.has(deleteOperationKey) || busyOperationKeys.has(applyOperationKey ?? '')}
                      onClick={() => onDelete(skin)}
                    >
                      {busyOperationKeys.has(deleteOperationKey)
                        ? 'Excluindo…'
                        : deleteConfirmSkinId === skin.id
                          ? 'Confirmar exclusão'
                          : 'Excluir'}
                    </button>
                  </div>
                  {deleteConfirmSkinId === skin.id && (
                    <Notice kind="warning" compact>
                      Remove da biblioteca. Instâncias onde ela já foi aplicada não mudam.
                    </Notice>
                  )}
                  {feedback && <Notice kind={feedback.kind} compact>{feedback.message}</Notice>}
                </div>
              </article>
            )
          })}
        </div>
      )}

      <span className="studio-skins__widget-count" aria-hidden="true">
        {deviceWidgets.length} widget{deviceWidgets.length === 1 ? '' : 's'} no layout
      </span>
    </div>
  )
}

export function SkinsGallery({
  targetWidget,
  reloadToken,
  onOpenDevice,
  onSelectTarget,
  applySkin,
  clearSkin,
  onMutationConfirmed,
  deviceWidgets,
  onPreviewSkin,
}: SkinsGalleryProps) {
  const [state, dispatch] = useReducer(skinLibraryReducer, INITIAL_SKIN_LIBRARY_STATE)
  const [filterByTarget, setFilterByTarget] = useState<Record<string, SkinFilterKey>>({})
  const [busyOperationKeys, setBusyOperationKeys] = useState<Set<string>>(() => new Set())
  const [deleteConfirmSkinId, setDeleteConfirmSkinId] = useState<string | null>(null)
  const [selectedSkin, setSelectedSkin] = useState<SkinMeta | null>(null)
  const [feedbackByOperationKey, setFeedbackByOperationKey] = useState<Record<string, OperationFeedback>>({})
  const requestIdRef = useRef(0)
  const mountedRef = useRef(true)
  const deleteTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const detailReturnFocusRef = useRef<HTMLButtonElement>(null)
  const pendingPreviewIdsRef = useRef(new Set<string>())

  const targetKey = isSkinnableWidget(targetWidget) ? targetWidget?.id ?? null : null
  const filterKey = targetKey ?? '__none__'
  const filter = filterByTarget[filterKey] ?? (targetKey ? 'compatible' : 'all')

  const beginOperation = (operationKey: string) => {
    setBusyOperationKeys(current => new Set(current).add(operationKey))
  }

  const endOperation = (operationKey: string) => {
    setBusyOperationKeys(current => {
      const next = new Set(current)
      next.delete(operationKey)
      return next
    })
  }

  const loadLibrary = useCallback(async () => {
    const requestId = ++requestIdRef.current
    dispatch({ type: 'request', requestId })
    try {
      const response = await requestSkinLibrary()
      if (mountedRef.current) dispatch({ type: 'success', requestId, skins: response.skins })
    } catch {
      if (mountedRef.current) dispatch({ type: 'failure', requestId })
    }
  }, [])

  useEffect(() => { void loadLibrary() }, [loadLibrary, reloadToken])

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      if (deleteTimerRef.current) clearTimeout(deleteTimerRef.current)
    }
  }, [])

  const setOperationFeedback = (operationKey: string, feedback: OperationFeedback) => {
    if (!mountedRef.current) return
    setFeedbackByOperationKey(current => ({ ...current, [operationKey]: feedback }))
  }

  const loadSkinPreview = useCallback(async (skinId: string) => {
    if (pendingPreviewIdsRef.current.has(skinId)) return
    pendingPreviewIdsRef.current.add(skinId)
    dispatch({ type: 'detail_request', skinId })
    try {
      const detail = await requestSkinDetail(skinId)
      if (mountedRef.current) {
        dispatch({ type: 'detail_success', skinId: detail.skin.id, html: detail.skin.html })
      }
    } catch (error) {
      if (mountedRef.current) {
        dispatch({
          type: 'detail_failure',
          skinId,
          message: error instanceof Error ? error.message : 'Não foi possível carregar este preview.',
        })
      }
    } finally {
      pendingPreviewIdsRef.current.delete(skinId)
    }
  }, [])

  const handleApply = async (skin: SkinMeta) => {
    const target = targetWidget
    if (!target || !isSkinnableWidget(target) || target.type !== skin.widget_type) return
    const operationKey = `apply:${target.id}:${skin.id}`
    beginOperation(operationKey)
    const result = applySkin
      ? await applySkin(skin.id, target.id)
      : await runApplySkinOperation({
          skinId: skin.id,
          targetWidgetId: target.id,
          requestApply: requestApplySkin,
          onConfirmed: onMutationConfirmed,
        })
    if (applySkin && 'status' in result && result.status === 'success') onMutationConfirmed(target.id)
    setOperationFeedback(operationKey, feedbackFromSkinOperation(result))
    if (mountedRef.current) endOperation(operationKey)
  }

  const handleDelete = async (skin: SkinMeta) => {
    if (deleteConfirmSkinId !== skin.id) {
      if (deleteTimerRef.current) clearTimeout(deleteTimerRef.current)
      setDeleteConfirmSkinId(skin.id)
      deleteTimerRef.current = setTimeout(() => {
        if (mountedRef.current) setDeleteConfirmSkinId(current => current === skin.id ? null : current)
      }, 3_000)
      return
    }

    if (deleteTimerRef.current) clearTimeout(deleteTimerRef.current)
    deleteTimerRef.current = null
    setDeleteConfirmSkinId(null)
    const operationKey = `delete:${skin.id}`
    beginOperation(operationKey)
    const result = await runDeleteSkinOperation({ skinId: skin.id, requestDelete: requestDeleteSkin })
    if (result.ok && mountedRef.current) {
      dispatch({ type: 'delete_success', skinId: skin.id })
      if (selectedSkin?.id === skin.id) setSelectedSkin(null)
    } else if (!result.ok) {
      setOperationFeedback(operationKey, { kind: 'error', message: result.message })
    }
    if (mountedRef.current) endOperation(operationKey)
  }

  const handleClearTargetSkin = async () => {
    const target = targetWidget
    if (!target || !isSkinnableWidget(target)) return
    const operationKey = `clear:${target.id}`
    beginOperation(operationKey)
    const result = clearSkin
      ? await clearSkin(target.id)
      : await runClearSkinOperation({
          targetWidgetId: target.id,
          requestClear: requestClearSkin,
          onConfirmed: onMutationConfirmed,
        })
    if (clearSkin && 'status' in result && result.status === 'success') onMutationConfirmed(target.id)
    setOperationFeedback(operationKey, feedbackFromSkinOperation(result))
    if (mountedRef.current) endOperation(operationKey)
  }

  return (
    <>
      <SkinsGalleryView
        state={state}
        deviceWidgets={deviceWidgets}
        targetWidget={targetWidget}
        filter={filter}
        busyOperationKeys={busyOperationKeys}
        deleteConfirmSkinId={deleteConfirmSkinId}
        selectedSkinId={selectedSkin?.id ?? null}
        feedbackByOperationKey={feedbackByOperationKey}
        onFilterChange={nextFilter => setFilterByTarget(current => ({ ...current, [filterKey]: nextFilter }))}
        onApply={skin => void handleApply(skin)}
        onDelete={skin => void handleDelete(skin)}
        onOpenDetail={(skin, trigger) => {
          detailReturnFocusRef.current = trigger
          setSelectedSkin(skin)
          void loadSkinPreview(skin.id)
        }}
        onClearTargetSkin={() => void handleClearTargetSkin()}
        onOpenDevice={onOpenDevice}
        onSelectTarget={onSelectTarget}
        onLoadSkinPreview={skinId => void loadSkinPreview(skinId)}
        onPreview={skin => {
          const html = skin ? state.htmls[skin.id] : undefined
          onPreviewSkin?.(skin && html && targetWidget ? { widgetId: targetWidget.id, html, name: skin.name } : null)
        }}
        onRetry={() => void loadLibrary()}
      />
      <SkinDetailDialog
        open={selectedSkin !== null}
        skin={selectedSkin}
        html={selectedSkin ? state.htmls[selectedSkin.id] : undefined}
        error={selectedSkin ? state.previewErrors[selectedSkin.id] : undefined}
        onRetry={() => { if (selectedSkin) void loadSkinPreview(selectedSkin.id) }}
        onClose={() => setSelectedSkin(null)}
        returnFocusRef={detailReturnFocusRef}
      />
    </>
  )
}
