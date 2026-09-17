import { useEffect, useRef, useState } from 'react'
import type { HtmlWidget, Widget, WidgetSize } from 'shared-types'
import type { QuickAction, QuickActionResult, UserProfile } from '../../types/desktop'
import { useTheme } from '../../contexts/ThemeContext'
import { WidgetGallery } from '../gallery/WidgetGallery'
import { SkinsGallery } from '../skins/SkinsGallery'
import { DeviceWorkspace } from './DeviceWorkspace'
import { WidgetInspector } from './WidgetInspector'
import { HtmlConfigModal } from '../widgets/HtmlConfigModal'
import { reconcileSelectedWidgetId } from './widgetStudioState'
import type { StudioTab } from './widgetStudioState'
import { nextStudioTabIndex } from './widgetStudioTabs'
import { studioThemeVariables } from './widgetStudioTheme'
import { createConfirmationPulseController } from './widgetStudioPulse'
import type { ConfirmationPulseController } from './widgetStudioPulse'
import './widget-studio.css'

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
  updateWidgetConfig?: (widgetId: string, config: Record<string, string | number | boolean>) => Promise<void>
  activeProfile?: UserProfile | null
}

const STUDIO_TABS: Array<{ id: StudioTab; label: string }> = [
  { id: 'device', label: 'Layout' },
  { id: 'catalog', label: 'Widgets' },
]

function getStudioCopy(profile?: UserProfile | null) {
  const firstName = profile?.name?.split(' ')[0]
  // Calma e curiosa (Pi) por padrão; acolhedora para idosos/baixa visão, direta para pro
  if (profile?.age_range === 'elderly' || profile?.visual_needs === 'low_vision' || profile?.visual_needs === 'high_contrast') {
    return {
      title: firstName ? `Seu device, ${firstName} — do seu jeito` : 'Seu device, do seu jeito',
      description: (
        <>
          Vamos deixar tudo grande e calmo. Adicione widgets, organize seu espaço e escolha uma
          aparência quando quiser.
        </>
      ),
    }
  }
  if (profile?.age_range === 'child' || profile?.interaction_style === 'playful') {
    return {
      title: 'Vamos montar seu device?',
      description: (
        <>
          Escolha um widget, encontre um espaço livre e deixe tudo com a sua cara.
        </>
      ),
    }
  }
  if (profile?.tech_familiarity === 'high' || profile?.id === 'ana-pro') {
    return {
      title: 'Seu device, por inteiro',
      description: (
        <>
          Organize o canvas, adicione widgets e altere a aparência da instância selecionada.
        </>
      ),
    }
  }
  return {
    title: 'Seu device, por inteiro',
    description: (
      <>
        Adicione widgets, organize o que aparece no device e personalize sua aparência.
      </>
    ),
  }
}

function StudioTabs({ activeTab, onChange }: { activeTab: StudioTab; onChange: (tab: StudioTab) => void }) {
  const focusTab = (index: number) => {
    const normalized = (index + STUDIO_TABS.length) % STUDIO_TABS.length
    const next = STUDIO_TABS[normalized].id
    onChange(next)
    requestAnimationFrame(() => document.getElementById(`studio-tab-${next}`)?.focus())
  }

  return (
    <div className="widget-studio__tabs" role="tablist" aria-label="Modos do estúdio">
      {STUDIO_TABS.map((tab, index) => (
        <button
          key={tab.id}
          id={`studio-tab-${tab.id}`}
          type="button"
          role="tab"
          aria-selected={activeTab === tab.id}
          aria-controls={activeTab === tab.id ? `studio-panel-${tab.id}` : undefined}
          tabIndex={activeTab === tab.id ? 0 : -1}
          onClick={() => onChange(tab.id)}
          onKeyDown={event => {
            const nextIndex = nextStudioTabIndex(index, STUDIO_TABS.length, event.key)
            if (nextIndex === null) return
            focusTab(nextIndex)
            event.preventDefault()
          }}
        >
          {tab.label}
        </button>
      ))}
    </div>
  )
}

export function WidgetStudio(props: WidgetStudioProps) {
  const { T } = useTheme()
  const [activeTab, setActiveTab] = useState<StudioTab>('device')
  const [selectedWidgetIdState, setSelectedWidgetId] = useState<string | null>(() => props.deviceWidgets[0]?.id ?? null)
  const [skinLibraryRevision, setSkinLibraryRevision] = useState(0)
  const [confirmedWidgetId, setConfirmedWidgetId] = useState<string | null>(null)
  const [configWidget, setConfigWidget] = useState<HtmlWidget | null>(null)
  const [skinsExpandedFor, setSkinsExpandedFor] = useState<string | null>(null)
  const confirmationPulseRef = useRef<ConfirmationPulseController | null>(null)
  const mountedRef = useRef(true)
  const inspectorSkinsRef = useRef<HTMLElement | null>(null)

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

  const selectedWidgetId = reconcileSelectedWidgetId(selectedWidgetIdState, props.deviceWidgets)
  const selectedWidget = props.deviceWidgets.find(widget => widget.id === selectedWidgetId) ?? null

  const confirmWidgetMutation = (widgetId: string) => {
    if (mountedRef.current) confirmationPulseRef.current?.confirm(widgetId)
  }

  const studioCopy = getStudioCopy(props.activeProfile)

  // Skins do inspetor abrem apenas para o widget selecionado; trocar a seleção
  // recolhe sozinho (estado derivado — sem efeito de reset).
  const skinsExpanded = selectedWidgetId !== null && skinsExpandedFor === selectedWidgetId

  const openInspectorSkins = () => {
    setSkinsExpandedFor(selectedWidgetId)
    requestAnimationFrame(() => inspectorSkinsRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }))
  }

  const scrollToDeviceStage = () => {
    document.getElementById('studio-device-stage')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }

  return (
    <main className="widget-studio" style={studioThemeVariables(T)}>
      <div className="widget-studio__inner">
        <header className="widget-studio__commandbar">
          <div className="widget-studio__identity">
            <h1>{studioCopy.title}</h1>
            <p className="widget-studio__subtitle">{studioCopy.description}</p>
          </div>
          <StudioTabs activeTab={activeTab} onChange={setActiveTab} />
          <div className="widget-studio__presence" aria-label="Estado das conexões">
            <span data-connected={props.connected}>
              Core {props.connected ? 'online' : 'offline'}
            </span>
            <span data-connected={Boolean(props.deviceConnected)}>
              Pi {props.deviceConnected ? 'online' : 'offline'}
            </span>
          </div>
        </header>

        <section
          className="widget-studio__panel"
          id={`studio-panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`studio-tab-${activeTab}`}
        >
          <div className="widget-studio__panel-content" key={activeTab}>
          {activeTab === 'device' ? (
            <DeviceWorkspace
              widgets={props.deviceWidgets}
              columns={props.currentColumns}
              uiScale={props.uiScale}
              selectedWidgetId={selectedWidgetId}
              confirmedWidgetId={confirmedWidgetId}
              onSelectWidget={setSelectedWidgetId}
              onOpenCatalog={() => setActiveTab('catalog')}
              onMoveWidget={props.moveWidget}
              onUndo={props.undoLayout}
              onRedo={props.redoLayout}
              inspector={selectedWidget ? (
                <div className="widget-studio__inspector-stack">
                  <WidgetInspector
                    key={selectedWidget.id}
                    widget={selectedWidget}
                    onResize={props.resizeWidget}
                    onRemove={props.removeWidget}
                    onEditConfig={setConfigWidget}
                    clearSkin={props.clearSkin}
                    onOpenSkins={openInspectorSkins}
                    onSkinLibraryChanged={() => {
                      if (mountedRef.current) setSkinLibraryRevision(revision => revision + 1)
                    }}
                    onMutationConfirmed={confirmWidgetMutation}
                  />
                  <section
                    ref={inspectorSkinsRef}
                    className="widget-studio__inspector-skins"
                    aria-label="Skins do widget selecionado"
                  >
                    <button
                      type="button"
                      className="widget-studio__inspector-skins-toggle"
                      aria-expanded={skinsExpanded}
                      aria-controls="studio-inspector-skins-body"
                      onClick={() => setSkinsExpandedFor(expanded => (expanded === selectedWidgetId ? null : selectedWidgetId))}
                    >
                      <span>Skins compatíveis</span>
                      <span aria-hidden="true">{skinsExpanded ? '−' : '+'}</span>
                    </button>
                    {skinsExpanded && (
                      <div id="studio-inspector-skins-body">
                        <SkinsGallery
                          deviceWidgets={props.deviceWidgets}
                          targetWidget={selectedWidget}
                          reloadToken={skinLibraryRevision}
                          onOpenDevice={scrollToDeviceStage}
                          onSelectTarget={setSelectedWidgetId}
                          applySkin={props.applySkin}
                          clearSkin={props.clearSkin}
                          onMutationConfirmed={confirmWidgetMutation}
                        />
                      </div>
                    )}
                  </section>
                </div>
              ) : (
                <div className="widget-studio__inspector-placeholder">
                  <span>Inspetor</span>
                  <strong>Nenhum widget selecionado</strong>
                  <p>
                    Selecione um widget no device para ajustar tamanho, posição ou aparência.
                  </p>
                </div>
              )}
            />
          ) : (
            <WidgetGallery
              handleQuickAction={props.handleQuickAction}
              removeWidget={props.removeWidget}
              deviceWidgets={props.deviceWidgets}
              isGenerating={props.isGenerating}
              onWidgetAdded={widgetId => {
                setSelectedWidgetId(widgetId)
                setActiveTab('device')
              }}
            />
          )}
          </div>
        </section>
      </div>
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
