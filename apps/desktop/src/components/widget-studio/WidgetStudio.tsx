import { useEffect, useRef, useState } from 'react'
import type { Widget, WidgetSize } from 'shared-types'
import type { QuickAction, QuickActionResult } from '../../types/desktop'
import { useTheme } from '../../contexts/ThemeContext'
import { WidgetGallery } from '../gallery/WidgetGallery'
import { SkinsGallery } from '../skins/SkinsGallery'
import { DeviceWorkspace } from './DeviceWorkspace'
import { WidgetInspector } from './WidgetInspector'
import { reconcileSelectedWidgetId } from './widgetStudioState'
import type { StudioTab } from './widgetStudioState'
import { nextStudioTabIndex } from './widgetStudioTabs'
import { studioThemeVariables } from './widgetStudioTheme'
import { createConfirmationPulseController } from './widgetStudioPulse'
import type { ConfirmationPulseController } from './widgetStudioPulse'
import './widget-studio.css'

export interface WidgetStudioProps {
  connected: boolean
  deviceWidgets: Widget[]
  currentColumns: number
  uiScale: number
  isGenerating: boolean
  handleQuickAction: (action: QuickAction, label?: string, size?: WidgetSize) => Promise<QuickActionResult>
  removeWidget: (widgetId: string, label?: string) => Promise<QuickActionResult>
  resizeWidget: (widgetId: string, size: WidgetSize) => Promise<QuickActionResult>
}

const STUDIO_TABS: Array<{ id: StudioTab; label: string }> = [
  { id: 'device', label: 'No device' },
  { id: 'catalog', label: 'Catálogo' },
  { id: 'skins', label: 'Skins' },
]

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
          aria-controls={`studio-panel-${tab.id}`}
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
  const confirmationPulseRef = useRef<ConfirmationPulseController | null>(null)
  const mountedRef = useRef(true)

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

  return (
    <main className="widget-studio" style={studioThemeVariables(T)}>
      <div className="widget-studio__inner">
        <header className="widget-studio__header">
          <div>
            <span className="widget-studio__eyebrow">Composição · device 800 × 480</span>
            <h1>Seu device, por inteiro</h1>
            <p>Selecione uma instância para organizar e personalizar o que aparece no Nexus.</p>
          </div>
          <span className="widget-studio__connection" data-connected={props.connected}>
            {props.connected ? 'Device conectado' : 'Device desconectado'}
          </span>
        </header>

        <StudioTabs activeTab={activeTab} onChange={setActiveTab} />

        <section
          className="widget-studio__panel"
          id={`studio-panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`studio-tab-${activeTab}`}
        >
          {activeTab === 'device' ? (
            <DeviceWorkspace
              connected={props.connected}
              widgets={props.deviceWidgets}
              columns={props.currentColumns}
              uiScale={props.uiScale}
              selectedWidgetId={selectedWidgetId}
              confirmedWidgetId={confirmedWidgetId}
              onSelectWidget={setSelectedWidgetId}
              onOpenCatalog={() => setActiveTab('catalog')}
              inspector={selectedWidget ? (
                <WidgetInspector
                  key={selectedWidget.id}
                  widget={selectedWidget}
                  onResize={props.resizeWidget}
                  onRemove={props.removeWidget}
                  onOpenSkins={() => setActiveTab('skins')}
                  onSkinLibraryChanged={() => {
                    if (mountedRef.current) setSkinLibraryRevision(revision => revision + 1)
                  }}
                  onMutationConfirmed={confirmWidgetMutation}
                />
              ) : (
                <div className="widget-studio__inspector-placeholder">
                  <span>Inspetor</span>
                  <strong>Nenhum widget selecionado</strong>
                  <p>Selecione uma instância no device para inspecioná-la.</p>
                </div>
              )}
            />
          ) : activeTab === 'catalog' ? (
            <WidgetGallery
              handleQuickAction={props.handleQuickAction}
              removeWidget={props.removeWidget}
              deviceWidgets={props.deviceWidgets}
              isGenerating={props.isGenerating}
            />
          ) : (
            <SkinsGallery
              deviceWidgets={props.deviceWidgets}
              targetWidget={selectedWidget}
              reloadToken={skinLibraryRevision}
              onOpenDevice={() => setActiveTab('device')}
              onMutationConfirmed={confirmWidgetMutation}
            />
          )}
        </section>
      </div>
    </main>
  )
}
