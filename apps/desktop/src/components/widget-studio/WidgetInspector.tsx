import { useEffect, useRef, useState } from 'react'
import type { HtmlWidget, Widget, WidgetSize } from 'shared-types'
import type { QuickActionResult } from '../../types/desktop'
import {
  getSkinSavePresentation,
  shouldShowSkinSaveFeedback,
  type SkinSaveFeedbackKind,
} from '../../utils/skinSaveState'
import {
  requestClearSkin,
  requestSaveSkin,
  requestSkinStatus,
} from './widgetStudioApi'
import { DEFAULT_WIDGET_SIZE } from 'shared-types'
import { formatWidgetSize, supportedSizesForWidget, WIDGET_TYPE_LABELS } from './widgetCatalog'
import { SizeFootprintPicker } from './SizeFootprintPicker'
import {
  createInstanceGuard,
  createRemoveConfirmationFlow,
  runGuardedQuickActionMutation,
  runRestoreMutation,
  runSaveMutation,
  scheduleRemoveConfirmation,
} from './widgetInspectorState'
import type { InspectorOperation, InstanceGuard, RemoveConfirmationFlow } from './widgetInspectorState'
import { isSkinnableWidget } from './widgetStudioState'
import type { StoredSkinMeta } from './widgetStudioState'

export type SkinStatus =
  | { phase: 'idle' | 'loading'; saved: false; skin: null }
  | { phase: 'ready'; saved: boolean; skin: StoredSkinMeta | null }
  | { phase: 'error'; saved: false; skin: null; message: string }

export interface WidgetInspectorViewProps {
  widget: Widget
  supportedSizes: WidgetSize[]
  skinStatus: SkinStatus
  operation: InspectorOperation
  removeConfirm: boolean
  skinName: string
  savingSkin?: boolean
  skinSaveFeedbackKind: SkinSaveFeedbackKind | null
  onSkinNameChange: (name: string) => void
  onResize: (size: WidgetSize) => void
  onOpenSkins: () => void
  onEditConfig?: (widget: HtmlWidget) => void
  onRestore: () => void
  onSave: () => void
  onRemove: () => void
}

function widgetSkinHtml(widget: Widget): string | undefined {
  switch (widget.type) {
    case 'media_player':
    case 'system_monitor':
    case 'button_grid':
      return widget._skin_html
    default:
      return undefined
  }
}

function operationFeedback(operation: InspectorOperation, skinSaveFeedbackKind: SkinSaveFeedbackKind | null) {
  if (!operation.message) return null
  if (skinSaveFeedbackKind && !shouldShowSkinSaveFeedback(skinSaveFeedbackKind)) return null
  return (
    <p
      className="widget-inspector__feedback"
      data-phase={operation.phase}
      role={operation.phase === 'error' ? 'alert' : 'status'}
    >
      {operation.message}
    </p>
  )
}

export function WidgetInspectorView({
  widget,
  supportedSizes,
  skinStatus,
  operation,
  removeConfirm,
  skinName,
  savingSkin = false,
  skinSaveFeedbackKind,
  onSkinNameChange,
  onResize,
  onOpenSkins,
  onEditConfig,
  onRestore,
  onSave,
  onRemove,
}: WidgetInspectorViewProps) {
  const pending = operation.phase === 'pending'
  const skinnable = isSkinnableWidget(widget)
  const activeSkinHtml = widgetSkinHtml(widget)
  const savedSkin = skinStatus.phase === 'ready' && skinStatus.saved ? skinStatus.skin : null
  const savePresentation = getSkinSavePresentation(savedSkin, savingSkin)
  const canNameSkin = Boolean(activeSkinHtml)
    && skinStatus.phase !== 'loading'
    && !skinStatus.saved
  const configurableHtml = widget.type === 'html'
    && Array.isArray(widget._config_schema)
    && widget._config_schema.length > 0

  return (
    <div className="widget-inspector" data-widget-id={widget.id}>
      <header className="widget-inspector__header">
        <strong>{widget.label ?? WIDGET_TYPE_LABELS[widget.type]}</strong>
        <span>{WIDGET_TYPE_LABELS[widget.type]}</span>
      </header>

      <section className="widget-inspector__section" aria-labelledby={`widget-size-${widget.id}`}>
        <h2 id={`widget-size-${widget.id}`}>Tamanho</h2>
        <SizeFootprintPicker
          sizes={supportedSizes}
          selected={widget.size ?? DEFAULT_WIDGET_SIZE[widget.type]}
          defaultSize={DEFAULT_WIDGET_SIZE[widget.type]}
          onSelect={size => {
            if (size !== widget.size) onResize(size)
          }}
          disabled={pending}
          label={`Tamanho de ${widget.label ?? WIDGET_TYPE_LABELS[widget.type]}`}
        />
        <p className="widget-inspector__hint">
          {`${supportedSizes.length} presets da grade para este widget.`}
        </p>
      </section>

      {configurableHtml && onEditConfig && (
        <section className="widget-inspector__section" aria-labelledby={`widget-content-${widget.id}`}>
          <h2 id={`widget-content-${widget.id}`}>Conteúdo</h2>
          <p className="widget-inspector__hint">Texto e opções exibidos por este widget.</p>
          <div className="widget-inspector__actions">
            <button type="button" onClick={() => onEditConfig(widget)}>Editar conteúdo</button>
          </div>
        </section>
      )}

      <section className="widget-inspector__section" aria-labelledby={`widget-appearance-${widget.id}`}>
        <h2 id={`widget-appearance-${widget.id}`}>Aparência</h2>
        {!skinnable ? (
          <p className="widget-inspector__appearance">Este widget usa a aparência nativa.</p>
        ) : (
          <>
            <p className="widget-inspector__appearance">
              {activeSkinHtml ? `Skin ativa${savedSkin ? `: ${savedSkin.name}` : ''}` : 'Aparência nativa'}
              {skinStatus.phase === 'loading' ? ' · consultando biblioteca…' : ''}
            </p>
            {skinStatus.phase === 'error' && (
              <p className="widget-inspector__feedback" data-phase="error" role="alert">
                {skinStatus.message}
              </p>
            )}
            <div className="widget-inspector__actions">
              <button type="button" onClick={onOpenSkins}>Abrir biblioteca de skins</button>
              {activeSkinHtml && (
                <button type="button" disabled={pending} onClick={onRestore}>
                  Voltar à nativa
                </button>
              )}
            </div>
            {canNameSkin && (
              <div className="widget-inspector__save">
                <label htmlFor={`skin-name-${widget.id}`}>Nome da skin</label>
                <input
                  id={`skin-name-${widget.id}`}
                  value={skinName}
                  disabled={pending}
                  onChange={event => onSkinNameChange(event.target.value)}
                  onKeyDown={event => {
                    if (event.key === 'Enter' && skinName.trim() && !pending) onSave()
                  }}
                />
                <button
                  type="button"
                  disabled={pending || savePresentation.disabled || !skinName.trim()}
                  onClick={onSave}
                >
                  {savePresentation.label.replace(/^\+ /, '')}
                </button>
              </div>
            )}
            {savedSkin && (
              <p className="widget-inspector__saved-skin">{savePresentation.label}</p>
            )}
          </>
        )}
      </section>

      {operationFeedback(operation, skinSaveFeedbackKind)}

      <section className="widget-inspector__section widget-inspector__instance" aria-labelledby={`widget-instance-${widget.id}`}>
        <h2 id={`widget-instance-${widget.id}`}>Instância</h2>
        <p className="widget-inspector__hint">Identificador usado pelo backend e pelo histórico.</p>
        <code className="widget-inspector__id">{widget.id}</code>
      </section>

      <section className="widget-inspector__section widget-inspector__danger" aria-labelledby={`widget-remove-${widget.id}`}>
        <h2 id={`widget-remove-${widget.id}`}>Zona de perigo</h2>
        <button type="button" disabled={pending} onClick={onRemove}>
          {removeConfirm ? 'Confirmar remoção' : 'Remover do device'}
        </button>
      </section>
    </div>
  )
}

export interface WidgetInspectorProps {
  widget: Widget
  onResize: (widgetId: string, size: WidgetSize) => Promise<QuickActionResult>
  onRemove: (widgetId: string, label?: string) => Promise<QuickActionResult>
  onEditConfig?: (widget: HtmlWidget) => void
  clearSkin?: (widgetId: string) => Promise<QuickActionResult>
  onOpenSkins: () => void
  onSkinLibraryChanged: () => void
  onMutationConfirmed: (widgetId: string) => void
}

const IDLE_OPERATION: InspectorOperation = { phase: 'idle', message: null }

export function WidgetInspector({
  widget,
  onResize,
  onRemove,
  onEditConfig,
  clearSkin,
  onOpenSkins,
  onSkinLibraryChanged,
  onMutationConfirmed,
}: WidgetInspectorProps) {
  const [skinQuery, setSkinQuery] = useState<{ html: string; status: SkinStatus } | null>(null)
  const [operation, setOperation] = useState<InspectorOperation>(IDLE_OPERATION)
  const [removeConfirm, setRemoveConfirm] = useState(false)
  const [skinName, setSkinName] = useState('')
  const [savingSkin, setSavingSkin] = useState(false)
  const [skinSaveFeedbackKind, setSkinSaveFeedbackKind] = useState<SkinSaveFeedbackKind | null>(null)
  const instanceGuardRef = useRef<InstanceGuard | null>(null)
  const removeFlowRef = useRef<RemoveConfirmationFlow | null>(null)
  const activeSkinHtml = widgetSkinHtml(widget)
  const skinnable = isSkinnableWidget(widget)
  const widgetId = widget.id
  const visibleSkinStatus: SkinStatus = !skinnable || !activeSkinHtml
    ? { phase: 'idle', saved: false, skin: null }
    : skinQuery?.html === activeSkinHtml
      ? skinQuery.status
      : { phase: 'loading', saved: false, skin: null }

  if (instanceGuardRef.current === null) instanceGuardRef.current = createInstanceGuard()

  useEffect(() => {
    const guard = instanceGuardRef.current
    if (!guard) return
    guard.activate()
    const removeFlow = createRemoveConfirmationFlow({
      schedule: scheduleRemoveConfirmation,
      cancel: clearTimeout,
      onConfirmChange: setRemoveConfirm,
    })
    removeFlowRef.current = removeFlow
    return () => {
      guard.invalidate()
      removeFlow.dispose()
      if (removeFlowRef.current === removeFlow) removeFlowRef.current = null
    }
  }, [])

  useEffect(() => {
    if (!skinnable || !activeSkinHtml) return

    let current = true
    const isCurrent = instanceGuardRef.current?.capture() ?? (() => false)
    void requestSkinStatus(widgetId)
      .then(response => {
        if (!current || !isCurrent()) return
        setSkinQuery({
          html: activeSkinHtml,
          status: {
            phase: 'ready',
            saved: response.saved,
            skin: response.saved ? response.skin : null,
          },
        })
      })
      .catch(error => {
        if (!current || !isCurrent()) return
        setSkinQuery({
          html: activeSkinHtml,
          status: {
            phase: 'error',
            saved: false,
            skin: null,
            message: error instanceof Error ? error.message : 'Não foi possível consultar a skin ativa.',
          },
        })
      })

    return () => { current = false }
  }, [activeSkinHtml, skinnable, widgetId])

  const handleResize = async (size: WidgetSize) => {
    if (operation.phase === 'pending' || widget.size === size) return
    setSkinSaveFeedbackKind(null)
    setOperation({ phase: 'pending', message: 'Redimensionando…' })
    const isCurrent = instanceGuardRef.current?.capture() ?? (() => false)
    await runGuardedQuickActionMutation({
      widgetId: widget.id,
      request: () => onResize(widget.id, size),
      successMessage: `Tamanho alterado para ${formatWidgetSize(size)}.`,
      fallbackMessage: 'Não foi possível redimensionar o widget.',
      onConfirmed: onMutationConfirmed,
      isCurrent,
      onOperation: setOperation,
    })
  }

  const handleRestore = async () => {
    if (operation.phase === 'pending') return
    setSkinSaveFeedbackKind(null)
    setOperation({ phase: 'pending', message: 'Restaurando aparência…' })
    const isCurrent = instanceGuardRef.current?.capture() ?? (() => false)
    await runRestoreMutation({
      widgetId: widget.id,
      request: async () => {
        if (!clearSkin) return requestClearSkin(widget.id)
        const result = await clearSkin(widget.id)
        if (result.status !== 'success') {
          throw new Error(result.message ?? 'Não foi possível restaurar a aparência nativa.')
        }
      },
      successMessage: 'Aparência nativa restaurada.',
      fallbackMessage: 'Não foi possível restaurar a aparência nativa.',
      isCurrent,
      onOperation: setOperation,
      onConfirmed: onMutationConfirmed,
    })
  }

  const handleSave = async () => {
    const trimmedName = skinName.trim()
    if (operation.phase === 'pending' || !activeSkinHtml || !trimmedName) return
    setSavingSkin(true)
    setSkinSaveFeedbackKind(null)
    setOperation({ phase: 'pending', message: 'Salvando skin…' })
    const isCurrent = instanceGuardRef.current?.capture() ?? (() => false)
    await runSaveMutation({
      request: () => requestSaveSkin(widget.id, trimmedName),
      fallbackMessage: 'Não foi possível salvar a skin.',
      isCurrent,
      onAdoptSkin: skin => {
        setSkinQuery({
          html: activeSkinHtml,
          status: { phase: 'ready', saved: true, skin },
        })
        setSkinName('')
      },
      onLibraryChanged: onSkinLibraryChanged,
      onOperation: setOperation,
      onFeedbackKind: setSkinSaveFeedbackKind,
      onSavingChange: setSavingSkin,
    })
  }

  const handleRemove = async () => {
    if (operation.phase === 'pending' || !removeFlowRef.current) return
    await removeFlowRef.current.click(async () => {
      setSkinSaveFeedbackKind(null)
      setOperation({ phase: 'pending', message: 'Removendo widget…' })
      const isCurrent = instanceGuardRef.current?.capture() ?? (() => false)
      await runGuardedQuickActionMutation({
        widgetId: widget.id,
        request: () => onRemove(widget.id, widget.label),
        successMessage: 'Widget removido do device.',
        fallbackMessage: 'Não foi possível remover o widget.',
        onConfirmed: onMutationConfirmed,
        isCurrent,
        onOperation: setOperation,
      })
    })
  }

  return (
    <WidgetInspectorView
      widget={widget}
      supportedSizes={supportedSizesForWidget(widget)}
      skinStatus={visibleSkinStatus}
      operation={operation}
      removeConfirm={removeConfirm}
      skinName={skinName}
      savingSkin={savingSkin}
      skinSaveFeedbackKind={skinSaveFeedbackKind}
      onSkinNameChange={setSkinName}
      onResize={size => { void handleResize(size) }}
      onOpenSkins={onOpenSkins}
      onEditConfig={onEditConfig}
      onRestore={() => { void handleRestore() }}
      onSave={() => { void handleSave() }}
      onRemove={() => { void handleRemove() }}
    />
  )
}
