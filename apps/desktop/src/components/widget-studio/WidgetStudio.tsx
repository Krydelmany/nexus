import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { HtmlWidget, Widget, WidgetSize } from 'shared-types'
import type { QuickAction, QuickActionResult, ClearAllWidgetsResult, UserProfile } from '../../types/desktop'
import { SERVER_URL } from '../../config'
import { useTheme } from '../../contexts/ThemeContext'
import { profileFirstName } from '../../utils/profileName'
import { WidgetGallery } from '../gallery/WidgetGallery'
import { SkinsGallery } from '../skins/SkinsGallery'
import { ConfirmButton } from '../shared/ConfirmButton'
import { DeviceWorkspace } from './DeviceWorkspace'
import { DeviceMobileQrButton } from './DeviceMobileQrButton'
import { WidgetInspector } from './WidgetInspector'
import type { SkinPreview } from './SkinPicker'
import { WidgetDetail } from './WidgetDetail'
import { WIDGET_CATALOG_ITEMS, formatWidgetSize, supportedSizesForWidget, type WidgetCatalogItem } from './widgetCatalog'
import { useSizePlans } from './useSizePlans'
import { HtmlConfigModal } from '../widgets/HtmlConfigModal'
import { StudioToast, type ToastKind, type ToastMessage } from './StudioToast'
import { reconcileSelectedWidgetId, resolveSkinsTarget, confirmationStep, layoutRevision, CLEAR_CONFIRM_WINDOW_MS } from './widgetStudioState'
import type { StudioLibraryTab } from './widgetStudioState'
import { studioThemeVariables } from './widgetStudioTheme'
import { createConfirmationPulseController } from './widgetStudioPulse'
import type { ConfirmationPulseController } from './widgetStudioPulse'
import './widget-studio.css'
import './studio-harmony.css'

export interface WidgetStudioProps {
  connected: boolean
  deviceConnected?: boolean
  deviceWidgets: Widget[]
  currentColumns: number
  uiScale: number
  isGenerating: boolean
  handleQuickAction: (action: QuickAction, label?: string, size?: WidgetSize) => Promise<QuickActionResult>
  removeWidget: (widgetId: string, label?: string) => Promise<QuickActionResult>
  resizeWidget: (widgetId: string, size: WidgetSize) => Promise<QuickActionResult>
  moveWidget?: (widgetId: string, gridColumn: number, gridRow: number) => Promise<QuickActionResult>
  applySkin?: (skinId: string, widgetId: string) => Promise<QuickActionResult>
  clearSkin?: (widgetId: string) => Promise<QuickActionResult>
  undoLayout?: () => Promise<QuickActionResult>
  redoLayout?: () => Promise<QuickActionResult>
  clearAllWidgets?: (options?: { confirmed?: boolean }) => Promise<ClearAllWidgetsResult | void> | void
  updateWidgetConfig?: (widgetId: string, config: Record<string, string | number | boolean>) => Promise<void>
  activeProfile?: UserProfile | null
}

const TOAST_MS = 2600
const LIBRARY_STORAGE_KEY = 'nexus.studio.library'
const LIBRARY_TAB_STORAGE_KEY = 'nexus.studio.libraryTab'

function studioTitle(profile?: UserProfile | null) {
  const firstName = profileFirstName(profile)
  return firstName ? `Estúdio de Widgets · ${firstName}` : 'Estúdio de Widgets'
}

function studioSubtitle(profile?: UserProfile | null) {
  if (profile?.age_range === 'elderly' || profile?.visual_needs === 'low_vision' || profile?.visual_needs === 'high_contrast') {
    return 'Escolha um widget, arraste para o lugar e ajuste o tamanho. Tudo pode ser grande.'
  }
  if (profile?.age_range === 'child' || profile?.interaction_style === 'playful') {
    return 'Escolha um widget e arraste para o painel: do seu jeito.'
  }
  return 'Arraste para organizar, escolha o tamanho e ajuste a aparência.'
}

export function WidgetStudio(props: WidgetStudioProps) {
  const { T } = useTheme()
  // 1º hook é o useTheme: os ids de widget vêm do initializer preguiçoso (senão
  // o primeiro render receberia undefined e a seleção cairia no 1º widget).
  const [selectedWidgetIdState, setSelectedWidgetId] = useState<string | null>(
    () => props.deviceWidgets[0]?.id ?? null,
  )
  const [skinLibraryRevision, setSkinLibraryRevision] = useState(0)
  const [confirmedWidgetId, setConfirmedWidgetId] = useState<string | null>(null)
  const [configWidget, setConfigWidget] = useState<HtmlWidget | null>(null)
  // undefined = alvo das skins segue a seleção do inspetor; null = sem alvo.
  const [skinsTargetOverride, setSkinsTargetOverride] = useState<string | null | undefined>(undefined)
  const [libraryOpen, setLibraryOpen] = useState(() => (
    typeof window === 'undefined' ? true : window.localStorage.getItem(LIBRARY_STORAGE_KEY) !== 'collapsed'
  ))
  const [libraryTab, setLibraryTab] = useState<StudioLibraryTab>(() => (
    typeof window === 'undefined' ? 'widgets' : (window.localStorage.getItem(LIBRARY_TAB_STORAGE_KEY) === 'skins' ? 'skins' : 'widgets')
  ))
  const [confirmClear, setConfirmClear] = useState(false)
  // Detalhe de um widget da biblioteca: tem prioridade sobre o inspetor no painel direito.
  const [detailKey, setDetailKey] = useState<string | null>(null)
  // Skin sob o ponteiro: só o palco a mostra; nada vai ao Core.
  const [skinPreview, setSkinPreview] = useState<(SkinPreview & { widgetId: string; context: string }) | null>(null)
  // Tamanho sob o ponteiro: o palco mostra o painel como o Core o deixaria; nada é aplicado.
  const [sizePreview, setSizePreview] = useState<{ widgetId: string; size: WidgetSize } | null>(null)
  const [detailBusy, setDetailBusy] = useState(false)
  const [history, setHistory] = useState({ undo: 0, redo: 0 })
  const [toast, setToast] = useState<ToastMessage | null>(null)
  const confirmationPulseRef = useRef<ConfirmationPulseController | null>(null)
  const mountedRef = useRef(true)
  const toastKeyRef = useRef(0)

  useEffect(() => {
    mountedRef.current = true
    const pulse = createConfirmationPulseController({
      requestFrame: requestAnimationFrame,
      cancelFrame: cancelAnimationFrame,
      setTimer: setTimeout,
      clearTimer: clearTimeout,
      onValue: setConfirmedWidgetId,
    })
    confirmationPulseRef.current = pulse
    return () => {
      mountedRef.current = false
      pulse.dispose()
      if (confirmationPulseRef.current === pulse) confirmationPulseRef.current = null
    }
  }, [])

  // Só o que precisa de atenção vira aviso. Sucesso não: o próprio painel já mostra
  // o resultado (widget no palco, painel vazio), e "Painel limpo." só repete isso.
  const notify = useCallback((kind: ToastKind, text: string) => {
    if (!mountedRef.current || kind === 'success') return
    toastKeyRef.current += 1
    setToast({ key: toastKeyRef.current, kind, text })
  }, [])

  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => {
      setToast(current => (current?.key === toast.key ? null : current))
    }, TOAST_MS)
    return () => window.clearTimeout(timer)
  }, [toast])

  // Desarma a confirmação de limpeza depois da janela (com cleanup: sem vazar
  // timer nem atualizar estado depois do unmount).
  useEffect(() => {
    if (!confirmClear) return
    const timer = window.setTimeout(() => setConfirmClear(false), CLEAR_CONFIRM_WINDOW_MS)
    return () => window.clearTimeout(timer)
  }, [confirmClear])

  // O contador acompanha o histórico do backend: botões desabilitados quando não
  // há o que desfazer/refazer (o RightPanel já fazia isso; aqui vira o mesmo sinal).
  const widgetCount = props.deviceWidgets.length
  // Gatilho de recarga: a assinatura muda em QUALQUER alteração de layout (mover,
  // redimensionar, skin), não só na contagem — um move mantém a contagem e antes
  // deixava o "Desfazer" preso em 0, desabilitado, sem poder desfazer o move.
  const historyKey = useMemo(() => layoutRevision(props.deviceWidgets), [props.deviceWidgets])
  const refreshHistory = useCallback(() => {
    if (!props.connected) return
    fetch(`${SERVER_URL}/api/layout/history`)
      .then(response => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
      .then(data => setHistory({ undo: data.count ?? 0, redo: data.redo_count ?? 0 }))
      .catch(() => setHistory(current => current))
  }, [props.connected])

  // historyKey reexecuta a consulta a cada mudança de layout (mover, redimensionar, skin).
  useEffect(() => {
    refreshHistory()
  }, [refreshHistory, historyKey])

  const selectedWidgetId = reconcileSelectedWidgetId(selectedWidgetIdState, props.deviceWidgets)
  const selectedWidget = props.deviceWidgets.find(widget => widget.id === selectedWidgetId) ?? null
  // A prévia vale só no contexto em que nasceu (aba + seleção): trocar de widget ou
  // de aba com o ponteiro ainda sobre uma skin não a deixa presa no palco.
  const previewContext = `${libraryTab}:${selectedWidgetId ?? ''}`
  const previewSkin = (preview: (SkinPreview & { widgetId: string }) | null) => {
    setSkinPreview(preview ? { ...preview, context: previewContext } : null)
  }
  const activeSkinPreview = skinPreview
    && skinPreview.context === previewContext
    && props.deviceWidgets.some(widget => widget.id === skinPreview.widgetId)
    ? skinPreview
    : null
  const detailItem = detailKey ? WIDGET_CATALOG_ITEMS.find(item => item.key === detailKey) ?? null : null
  const detailInstance = detailItem ? props.deviceWidgets.find(detailItem.match) ?? null : null
  // O widget cujos tamanhos estão em exibição agora. O Core simula cada um (a grade
  // recompacta e recusa o que não cabe), então a prévia no palco é o resultado real.
  const sizeTarget = detailItem ? detailInstance : selectedWidget
  const sizeTargetSizes = detailItem ? detailItem.sizes : selectedWidget ? supportedSizesForWidget(selectedWidget) : []
  const sizePlans = useSizePlans(sizeTarget?.id ?? null, sizeTargetSizes, historyKey, props.connected && sizeTarget !== null)
  const activeSizePlan = sizePreview && sizeTarget?.id === sizePreview.widgetId ? sizePlans[sizePreview.size] : undefined
  const sizePreviewWidgets = activeSizePlan?.status === 'ok' ? activeSizePlan.widgets : null
  const stageWidgets = useMemo(() => {
    const base = sizePreviewWidgets ?? props.deviceWidgets
    return activeSkinPreview
      ? base.map(widget => (widget.id === activeSkinPreview.widgetId
        ? { ...widget, _skin_html: activeSkinPreview.html ?? undefined } as Widget
        : widget))
      : base
  }, [props.deviceWidgets, sizePreviewWidgets, activeSkinPreview])
  const stagePreviewLabel = activeSkinPreview
    ? `Prévia: ${activeSkinPreview.name}`
    : sizePreview && sizePreviewWidgets
      ? `Prévia: ${formatWidgetSize(sizePreview.size)}`
      : null
  const skinsTargetWidget = resolveSkinsTarget(skinsTargetOverride, selectedWidget, props.deviceWidgets)

  const selectWidget = (widgetId: string) => {
    setSkinsTargetOverride(undefined)
    setDetailKey(null)
    setSelectedWidgetId(widgetId)
  }

  const previewSize = (size: WidgetSize | null) => {
    setSizePreview(size && sizeTarget ? { widgetId: sizeTarget.id, size } : null)
  }

  const handleDetailAdd = async (item: WidgetCatalogItem, size: WidgetSize) => {
    setDetailBusy(true)
    try {
      const result = await props.handleQuickAction(item.quickAction, item.name, size)
      if (result.status === 'success') {
        notify('success', `${item.name} adicionado.`)
        if (result.widgetId) selectWidget(result.widgetId)
      } else {
        notify(result.status === 'duplicate' ? 'info' : 'error', result.message ?? 'Não foi possível adicionar o widget.')
      }
    } catch {
      notify('error', 'Não foi possível adicionar o widget.')
    } finally {
      if (mountedRef.current) setDetailBusy(false)
    }
  }

  const handleDetailResize = async (widget: Widget, size: WidgetSize) => {
    setDetailBusy(true)
    try {
      const result = await props.resizeWidget(widget.id, size)
      if (result.status === 'success') {
        notify('success', 'Tamanho aplicado.')
        confirmWidgetMutation(widget.id)
      } else {
        notify('error', result.message ?? 'Não foi possível mudar o tamanho.')
      }
    } catch {
      notify('error', 'Não foi possível mudar o tamanho.')
    } finally {
      if (mountedRef.current) setDetailBusy(false)
    }
  }

  const changeLibraryTab = (tab: StudioLibraryTab) => {
    setLibraryTab(tab)
    if (typeof window !== 'undefined') window.localStorage.setItem(LIBRARY_TAB_STORAGE_KEY, tab)
  }

  const selectSkinsTarget = (widgetId: string | null) => {
    setSkinsTargetOverride(widgetId)
    if (widgetId) setSelectedWidgetId(widgetId)
  }

  const confirmWidgetMutation = (widgetId: string) => {
    if (mountedRef.current) confirmationPulseRef.current?.confirm(widgetId)
  }

  // "Escolher skin" no inspetor leva a biblioteca de skins: abre a rail (se
  // estiver recolhida), troca a aba e fixa o alvo no widget selecionado.
  const openInspectorSkins = () => {
    setLibraryOpen(true)
    if (typeof window !== 'undefined') window.localStorage.setItem(LIBRARY_STORAGE_KEY, 'open')
    changeLibraryTab('skins')
    setSkinsTargetOverride(selectedWidgetId)
  }

  const scrollToDeviceStage = () => {
    document.getElementById('studio-device-stage')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }

  const toggleLibrary = () => {
    setLibraryOpen(open => {
      const next = !open
      window.localStorage.setItem(LIBRARY_STORAGE_KEY, next ? 'open' : 'collapsed')
      return next
    })
  }

  const runHistoryOperation = async (operation: (() => Promise<QuickActionResult>) | undefined) => {
    if (!operation) return
    try {
      const result = await operation()
      notify(
        result.status === 'success' ? 'success' : 'error',
        result.status === 'success' ? 'Alteração aplicada no painel.' : result.message ?? 'Não foi possível alterar o layout.',
      )
    } catch {
      notify('error', 'Não foi possível alterar o layout.')
    } finally {
      refreshHistory()
    }
  }

  const handleClearLayout = async () => {
    if (!props.clearAllWidgets || widgetCount === 0) return
    // Um único dono da confirmação aqui no estúdio; o hook NÃO deve confirmar de
    // novo (confirmed:true) — senão o clique 2 só armava o hook e "Painel
    // limpo." era anunciado sem nada ter sido limpo.
    const step = confirmationStep(confirmClear)
    setConfirmClear(step.armed)
    if (!step.run) return
    try {
      const result = await props.clearAllWidgets({ confirmed: true })
      if (result?.status === 'error') {
        notify('error', result.message ?? 'Não foi possível limpar o painel.')
        return
      }
      setSelectedWidgetId(null)
      notify('success', 'Painel limpo.')
    } catch {
      notify('error', 'Não foi possível limpar o painel.')
    }
  }

  const subtitle = useMemo(() => studioSubtitle(props.activeProfile), [props.activeProfile])

  return (
    <main className="widget-studio" style={studioThemeVariables(T)}>
      <div className="widget-studio__inner">
        <header className="widget-studio__topbar">
          <div className="widget-studio__identity">
            <h1>{studioTitle(props.activeProfile)}</h1>
            <p className="widget-studio__subtitle">{subtitle}</p>
          </div>

          <div className="widget-studio__topbar-actions">
            {/* Rótulo fixo: com "Ocultar/Biblioteca" a largura mudava no clique e o botão
                fugia de baixo do mouse. O estado fica no aria-expanded e no ícone, que
                preenche a coluna da esquerda quando a biblioteca está aberta. */}
            <button
              type="button"
              className="studio-button studio-button--quiet studio-library-toggle"
              aria-expanded={libraryOpen}
              aria-controls="studio-library"
              title={libraryOpen ? 'Ocultar a biblioteca' : 'Mostrar a biblioteca'}
              onClick={toggleLibrary}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <rect x="3" y="4" width="18" height="16" rx="2" />
                <line x1="9.5" y1="4" x2="9.5" y2="20" />
                <rect className="studio-library-toggle__pane" x="3" y="4" width="6.5" height="16" rx="2" fill="currentColor" stroke="none" />
              </svg>
              Biblioteca
            </button>
            {/* Conectado é o normal e não precisa de selo; só avisa quando falta o dispositivo. */}
            {!props.deviceConnected && (
              <span className="widget-studio__presence" role="status">
                Dispositivo não conectado
              </span>
            )}
          </div>
        </header>

        <div className="widget-studio__desk" data-library={libraryOpen ? 'open' : 'collapsed'}>
          <div className="widget-studio__library-slot">
            <section
              className="widget-studio__library nexus-scroll"
              id="studio-library"
              aria-label="Biblioteca do estúdio"
              data-open={libraryOpen}
              inert={!libraryOpen}
            >
              <div className="widget-studio__library-tabs" role="tablist" aria-label="Seção da biblioteca">
                <button
                  type="button"
                  role="tab"
                  id="studio-library-tab-widgets"
                  aria-selected={libraryTab === 'widgets'}
                  aria-controls="studio-library-panel"
                  className="widget-studio__library-tab"
                  onClick={() => changeLibraryTab('widgets')}
                >
                  Widgets
                </button>
                <button
                  type="button"
                  role="tab"
                  id="studio-library-tab-skins"
                  aria-selected={libraryTab === 'skins'}
                  aria-controls="studio-library-panel"
                  className="widget-studio__library-tab"
                  onClick={() => changeLibraryTab('skins')}
                >
                  Skins
                </button>
              </div>

              <div
                id="studio-library-panel"
                role="tabpanel"
                aria-labelledby={libraryTab === 'widgets' ? 'studio-library-tab-widgets' : 'studio-library-tab-skins'}
              >
                {libraryTab === 'widgets' ? (
                  <WidgetGallery
                    handleQuickAction={props.handleQuickAction}
                    removeWidget={props.removeWidget}
                    deviceWidgets={props.deviceWidgets}
                    isGenerating={props.isGenerating}
                    onWidgetAdded={widgetId => {
                      setSkinsTargetOverride(undefined)
                      setDetailKey(null)
                      setSelectedWidgetId(widgetId)
                    }}
                    onSelectWidget={selectWidget}
                    onOpenDetail={setDetailKey}
                    activeDetailKey={detailKey}
                  />
                ) : (
                  <SkinsGallery
                    deviceWidgets={props.deviceWidgets}
                    targetWidget={skinsTargetWidget}
                    reloadToken={skinLibraryRevision}
                    onOpenDevice={scrollToDeviceStage}
                    onSelectTarget={selectSkinsTarget}
                    applySkin={props.applySkin}
                    clearSkin={props.clearSkin}
                    onMutationConfirmed={confirmWidgetMutation}
                    onPreviewSkin={previewSkin}
                  />
                )}
              </div>
            </section>
          </div>

          <div className="widget-studio__stage-col">
            <div className="widget-studio__stage-toolbar" role="toolbar" aria-label="Ações do painel">
              <button
                type="button"
                className="studio-button studio-button--quiet"
                disabled={!props.undoLayout || history.undo === 0}
                onClick={() => void runHistoryOperation(props.undoLayout)}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="m9 14-5-5 5-5" />
                  <path d="M20 20v-7a4 4 0 00-4-4H4" />
                </svg>
                Desfazer
              </button>
              <button
                type="button"
                className="studio-button studio-button--quiet"
                disabled={!props.redoLayout || history.redo === 0}
                onClick={() => void runHistoryOperation(props.redoLayout)}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="m15 14 5-5-5-5" />
                  <path d="M4 20v-7a4 4 0 014-4h12" />
                </svg>
                Refazer
              </button>
              <span className="widget-studio__stage-actions-spacer" aria-hidden="true" />
              <DeviceMobileQrButton />
              {/* O wrapper recebe a animação de entrada da barra; o botão fica livre para
                  animar o próprio "armado" sem reiniciar a entrada ao desarmar. */}
              <span className="widget-studio__stage-action">
                <ConfirmButton
                  variant="toolbar"
                  armed={confirmClear}
                  idleLabel="Limpar painel"
                  armedLabel="Confirmar limpeza"
                  disabled={!props.clearAllWidgets || widgetCount === 0}
                  onClick={() => void handleClearLayout()}
                />
              </span>
            </div>

            <DeviceWorkspace
              widgets={stageWidgets}
              previewLabel={stagePreviewLabel}
              columns={props.currentColumns}
              uiScale={props.uiScale}
              selectedWidgetId={selectedWidgetId}
              confirmedWidgetId={confirmedWidgetId}
              connected={Boolean(props.deviceConnected)}
              activeProfile={props.activeProfile}
              onSelectWidget={selectWidget}
              onMoveWidget={props.moveWidget}
              onNotify={notify}
            />
          </div>

          <aside className="widget-studio__inspector-rail nexus-scroll" aria-label="Inspetor do widget">
            {detailItem ? (
              <WidgetDetail
                key={detailItem.key}
                item={detailItem}
                deviceWidgets={props.deviceWidgets}
                busy={detailBusy}
                plans={detailInstance ? sizePlans : undefined}
                onPreviewSize={previewSize}
                onAdd={(item, size) => void handleDetailAdd(item, size)}
                onResize={(widget, size) => void handleDetailResize(widget, size)}
                onShowInstance={selectWidget}
                onClose={() => setDetailKey(null)}
              />
            ) : selectedWidget ? (
              <div className="widget-studio__inspector-stack">
                <WidgetInspector
                  key={selectedWidget.id}
                  widget={selectedWidget}
                  onResize={props.resizeWidget}
                  onRemove={props.removeWidget}
                  onEditConfig={setConfigWidget}
                  clearSkin={props.clearSkin}
                  applySkin={props.applySkin}
                  columns={props.currentColumns}
                  skinReloadToken={skinLibraryRevision}
                  onOpenSkins={openInspectorSkins}
                  onSkinLibraryChanged={() => {
                    if (mountedRef.current) setSkinLibraryRevision(revision => revision + 1)
                  }}
                  onMutationConfirmed={confirmWidgetMutation}
                  onPreviewSkin={preview => previewSkin(preview && selectedWidget ? { ...preview, widgetId: selectedWidget.id } : null)}
                  sizePlans={sizePlans}
                  onPreviewSize={previewSize}
                />
              </div>
            ) : (
              <div className="widget-studio__inspector-placeholder">
                <span>Inspetor</span>
                <strong>Nenhum widget selecionado</strong>
                <p>Selecione um widget no painel para ajustar tamanho, posição ou aparência.</p>
              </div>
            )}
          </aside>
        </div>
      </div>

      <StudioToast message={toast} onDismiss={() => setToast(null)} />

      {configWidget && props.updateWidgetConfig && (
        <HtmlConfigModal
          widget={configWidget}
          onClose={() => setConfigWidget(null)}
          onSave={props.updateWidgetConfig}
        />
      )}
    </main>
  )
}
