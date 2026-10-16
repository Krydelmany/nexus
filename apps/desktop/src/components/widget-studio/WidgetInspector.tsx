import { useEffect, useRef, useState } from 'react'
import type { HtmlWidget, Widget, WidgetSize } from 'shared-types'
import type { QuickActionResult } from '../../types/desktop'
import {
  getSkinSavePresentation,
  shouldShowSkinSaveFeedback,
  type SkinSaveFeedbackKind,
} from '../../utils/skinSaveState'
import {
  requestApplySkin,
  requestClearSkin,
  requestSaveSkin,
  requestSkinStatus,
} from './widgetStudioApi'
import { DEFAULT_WIDGET_SIZE } from 'shared-types'
import { formatWidgetSize, supportedSizesForWidget, WIDGET_TYPE_LABELS } from './widgetCatalog'
import { SizeFootprintPicker } from './SizeFootprintPicker'
import { SkinPicker, type SkinPreview } from './SkinPicker'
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
  columns?: number
  /** Muda quando a biblioteca de skins muda (salvar/excluir): o seletor recarrega. */
  skinReloadToken?: number
  onApplySkin?: (skinId: string) => void
  onSkinNameChange: (name: string) => void
  onResize: (size: WidgetSize) => void
  onOpenSkins: () => void
  onEditConfig?: (widget: HtmlWidget) => void
  onRestore: () => void
  onSave: () => void
  onRemove: () => void
  onPreviewSkin?: (preview: SkinPreview | null) => void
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
  // Sucesso não precisa de frase: o palco já mostra a mudança.
  if (!operation.message || operation.phase === 'success') return null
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
  columns = 2,
  skinReloadToken = 0,
  onApplySkin,
  onSkinNameChange,
  onResize,
  onOpenSkins,
  onEditConfig,
  onRestore,
  onSave,
  onRemove,
  onPreviewSkin,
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
        {widget.label && widget.label !== WIDGET_TYPE_LABELS[widget.type] && (
          <span>{WIDGET_TYPE_LABELS[widget.type]}</span>
        )}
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
      </section>

      {configurableHtml && onEditConfig && (
        <section className="widget-inspector__section" aria-labelledby={`widget-content-${widget.id}`}>
          <h2 id={`widget-content-${widget.id}`}>Conteúdo</h2>
          <div className="widget-inspector__actions">
            <button type="button" onClick={() => onEditConfig(widget)}>Editar conteúdo</button>
          </div>
        </section>
      )}

      {skinnable && (
      <section className="widget-inspector__section" aria-labelledby={`widget-appearance-${widget.id}`}>
        <h2 id={`widget-appearance-${widget.id}`}>Aparência</h2>
        {skinnable && (
          <>
            <p className="widget-inspector__appearance">
              {!activeSkinHtml
                ? 'Aparência nativa.'
                : savedSkin
                  ? `Skin ${savedSkin.name}.`
                  : skinStatus.phase === 'loading'
                    ? 'Conferindo a biblioteca…'
                    : 'Skin personalizada, ainda não salva.'}
            </p>
            {skinStatus.phase === 'error' && (
              <p className="widget-inspector__feedback" data-phase="error" role="alert">
                {skinStatus.message}
              </p>
            )}
            <SkinPicker
              key={`${widget.type}-${skinReloadToken}`}
              widget={widget}
              columns={columns}
              activeSkinId={savedSkin?.id ?? null}
              disabled={pending}
              onApply={skinId => onApplySkin?.(skinId)}
              onRestore={onRestore}
              onPreview={onPreviewSkin}
            />
            <div className="widget-inspector__actions">
              <button type="button" onClick={onOpenSkins}>Gerenciar skins</button>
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
      )}

      {operationFeedback(operation, skinSaveFeedbackKind)}

      <footer className="widget-inspector__footer">
        <button
          type="button"
          className="widget-inspector__remove"
          data-armed={removeConfirm || undefined}
          disabled={pending}
          onClick={onRemove}
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M4 7h16" />
            <path d="M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" />
            <path d="M6.5 7l.8 11.2a2 2 0 0 0 2 1.8h5.4a2 2 0 0 0 2-1.8L17.5 7" />
            <path d="M10 11v5M14 11v5" />
          </svg>
          {removeConfirm ? 'Confirmar remoção' : 'Remover do dispositivo'}
        </button>
        {removeConfirm && (
          <p className="widget-inspector__remove-note" role="status">
            Toque de novo para remover. Isso não pode ser desfeito.
          </p>
        )}
      </footer>
    </div>
  )
}

export interface WidgetInspectorProps {
  widget: Widget
  onResize: (widgetId: string, size: WidgetSize) => Promise<QuickActionResult>
  onRemove: (widgetId: string, label?: string) => Promise<QuickActionResult>
  onEditConfig?: (widget: HtmlWidget) => void
  clearSkin?: (widgetId: string) => Promise<QuickActionResult>
  applySkin?: (skinId: string, widgetId: string) => Promise<QuickActionResult>
  columns?: number
  skinReloadToken?: number
  onOpenSkins: () => void
  onSkinLibraryChanged: () => void
  onMutationConfirmed: (widgetId: string) => void
  onPreviewSkin?: (preview: SkinPreview | null) => void
}

const IDLE_OPERATION: InspectorOperation = { phase: 'idle', message: null }

export function WidgetInspector({
  widget,
  onResize,
  onRemove,
  onEditConfig,
  clearSkin,
  applySkin,
  columns,
  skinReloadToken,
  onOpenSkins,
  onSkinLibraryChanged,
  onMutationConfirmed,
  onPreviewSkin,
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

  const handleApplySkin = async (skinId: string) => {
    if (operation.phase === 'pending') return
    setSkinSaveFeedbackKind(null)
    setOperation({ phase: 'pending', message: 'Aplicando aparência…' })
    const isCurrent = instanceGuardRef.current?.capture() ?? (() => false)
    await runGuardedQuickActionMutation({
      widgetId: widget.id,
      request: async () => {
        if (applySkin) return applySkin(skinId, widget.id)
        await requestApplySkin(skinId, widget.id)
        return { status: 'success' as const }
      },
      successMessage: 'Aparência aplicada.',
      fallbackMessage: 'Não foi possível aplicar a skin.',
      onConfirmed: onMutationConfirmed,
      isCurrent,
      onOperation: setOperation,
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
      columns={columns}
      skinReloadToken={skinReloadToken}
      onApplySkin={skinId => { void handleApplySkin(skinId) }}
      onSkinNameChange={setSkinName}
      onResize={size => { void handleResize(size) }}
      onOpenSkins={onOpenSkins}
      onEditConfig={onEditConfig}
      onRestore={() => { void handleRestore() }}
      onSave={() => { void handleSave() }}
      onRemove={() => { void handleRemove() }}
      onPreviewSkin={onPreviewSkin}
    />
  )
}
