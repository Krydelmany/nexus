import { Suspense, lazy, useEffect, useLayoutEffect, useState } from 'react'
import './index.css'
import { ThemeProvider, useTheme } from './contexts/ThemeContext'
import { ChatPanel } from './components/chat/ChatPanel'
import { Sidebar } from './components/layout/Sidebar'
import { RightPanel } from './components/layout/RightPanel'
import { useDesktopController } from './hooks/useDesktopController'
import type { NavPage } from './types/desktop'

const PluginsPanel = lazy(() => import('./components/plugins/PluginsPanel').then(module => ({ default: module.PluginsPanel })))

const MetricsPanel = lazy(() => import('./components/metrics/MetricsPanel').then(module => ({
  default: module.MetricsPanel,
})))
const WidgetStudio = lazy(() => import('./components/widget-studio/WidgetStudio').then(module => ({
  default: module.WidgetStudio,
})))
const UserProfileModal = lazy(() => import('./components/profile/UserProfileModal').then(module => ({
  default: module.UserProfileModal,
})))
const SettingsPanel = lazy(() => import('./components/settings/SettingsPanel').then(module => ({
  default: module.SettingsPanel,
})))
const SupportPanel = lazy(() => import('./components/support/SupportPanel').then(module => ({
  default: module.SupportPanel,
})))
const LogsPanel = lazy(() => import('./components/activity/LogsPanel').then(module => ({
  default: module.LogsPanel,
})))

function PageLoading() {
  const { T } = useTheme()

  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        flex: 1,
        display: 'grid',
        placeItems: 'center',
        color: T.t3,
        fontFamily: T.sans,
        fontSize: 'calc(13px * var(--ui-scale, 1))',
      }}
    >
      Carregando…
    </div>
  )
}

function ModalLoading() {
  const { T } = useTheme()

  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 50,
        display: 'grid',
        placeItems: 'center',
        color: T.t2,
        background: 'rgba(0, 0, 0, 0.35)',
        backdropFilter: 'blur(8px)',
        fontFamily: T.sans,
        fontSize: 'calc(13px * var(--ui-scale, 1))',
      }}
    >
      Carregando perfil…
    </div>
  )
}

function ThemedApp() {
  const { T, themeKey } = useTheme()
  const [activePage, setActivePage] = useState<NavPage>('dashboard')
  const [profileModalOpen, setProfileModalOpen] = useState(false)
  const [showPreviewGrid, setShowPreviewGrid] = useState(() => localStorage.getItem('nexus.showPreviewGrid') === 'true')

  useEffect(() => {
    localStorage.setItem('nexus.showPreviewGrid', String(showPreviewGrid))
  }, [showPreviewGrid])

  const {
    connected,
    deviceConnected,
    promptInput,
    setPromptInput,
    isGenerating,
    pendingActions,
    chatHistory,
    deviceWidgets,
    currentColumns,
    clearConfirm,
    chatEndRef,
    handleSend,
    handleStop,
    handleQuickAction,
    resizeWidget,
    removeWidget,
    moveWidget,
    applySkin,
    clearSkin,
    undoLayout,
    redoLayout,
    clearAllWidgets,
    approveAction,
    clearChatHistory,
    clearOperationLog,
    handleRegenerate,
    updateWidgetConfig,
    thinkingStep,
    streamingContent,
    streamingMessageId,
    operationLog,
    userProfile,
  } = useDesktopController()

  // Calcula escala de acessibilidade baseada no perfil ativo
  const activeProfile = userProfile.activeProfile
  const uiScale = activeProfile?.visual_needs === 'low_vision'
    ? 1.3
    : activeProfile?.visual_needs === 'high_contrast'
    ? 1.15
    : activeProfile?.age_range === 'elderly'
    ? 1.2
    : activeProfile?.age_range === 'child'
    ? 1.15
    : 1

  useLayoutEffect(() => {
    const root = document.documentElement
    root.style.setProperty('--ui-scale', String(uiScale))

    return () => {
      root.style.removeProperty('--ui-scale')
    }
  }, [uiScale])

  return (
    <div style={{
      flex: 1,
      width: '100%',
      height: '100%',
      background: T.bg,
      position: 'relative',
      display: 'flex',
      overflow: 'hidden',
      transition: 'background 0.4s ease',
    }}>
      {/* Main UI Layer */}
      <div className="acrylic-panel" style={{
        flex: 1, zIndex: 1, display: 'flex', width: '100%', height: '100%'
      }}>
        <Sidebar
          active={activePage}
          setActive={setActivePage}
          activeProfile={userProfile.activeProfile}
          onOpenProfile={() => setProfileModalOpen(true)}
          connected={connected}
        />

        <div
          id="app-content"
          key={themeKey}
          tabIndex={-1}
          style={{
            flex: 1,
            display: 'flex',
            overflow: 'hidden',
            animation: 'themeIn 0.3s ease',
          }}
        >
        {
          /* O dashboard permanece montado e apenas oculto: voltar ao Assistente
             mostra a conversa em repouso, sem re-animar o histórico nem perder scroll,
             como em ChatGPT/Claude. */
        }
        <div
          aria-hidden={activePage !== 'dashboard'}
          style={{
            display: activePage === 'dashboard' ? 'flex' : 'none',
            flex: 1,
            minWidth: 0,
            overflow: 'hidden',
          }}
        >
          <ChatPanel
            connected={connected}
            chatHistory={chatHistory}
            isGenerating={isGenerating}
            promptInput={promptInput}
            setPromptInput={setPromptInput}
            handleSend={handleSend}
            handleStop={handleStop}
            clearChatHistory={clearChatHistory}
            chatEndRef={chatEndRef}
            handleQuickAction={handleQuickAction}
            pendingActions={pendingActions}
            approveAction={approveAction}
            deviceWidgets={deviceWidgets}
            thinkingStep={thinkingStep}
            streamingContent={streamingContent}
            streamingMessageId={streamingMessageId}
            activeProfile={userProfile.activeProfile}
          />

          <RightPanel
            pendingActions={pendingActions}
            approveAction={approveAction}
            deviceWidgets={deviceWidgets}
            currentColumns={currentColumns}
            uiScale={uiScale}
            clearAllWidgets={clearAllWidgets}
            clearConfirm={clearConfirm}
            connected={connected}
            deviceConnected={deviceConnected}
            onRegenerate={handleRegenerate}
            updateWidgetConfig={updateWidgetConfig}
            showPreviewGrid={showPreviewGrid}
            activeProfile={activeProfile}
          />
        </div>

        {activePage !== 'dashboard' && (
          <Suspense fallback={<PageLoading />}>
            <div key={activePage} style={{ display: 'flex', flex: 1, minWidth: 0, animation: 'pageIn 220ms var(--nexus-ease) both' }}>
            {activePage === 'plugins' ? (
              <PluginsPanel />
            ) : activePage === 'metrics' ? (
              <div style={{ flex: 1, background: 'transparent', overflow: 'hidden' }}>
                <MetricsPanel />
              </div>
            ) : activePage === 'settings' ? (
              <SettingsPanel
                showPreviewGrid={showPreviewGrid}
                onShowPreviewGridChange={setShowPreviewGrid}
              />
            ) : activePage === 'support' ? (
              <SupportPanel connected={connected} />
            ) : activePage === 'logs' ? (
              <LogsPanel entries={operationLog} onClear={clearOperationLog} />
            ) : activePage === 'widgets' ? (
              <WidgetStudio
                connected={connected}
                deviceConnected={deviceConnected}
                deviceWidgets={deviceWidgets}
                currentColumns={currentColumns}
                uiScale={uiScale}
                isGenerating={isGenerating}
                handleQuickAction={handleQuickAction}
                removeWidget={removeWidget}
                resizeWidget={resizeWidget}
                moveWidget={moveWidget}
                applySkin={applySkin}
                clearSkin={clearSkin}
                undoLayout={undoLayout}
                redoLayout={redoLayout}
                clearAllWidgets={clearAllWidgets}
                updateWidgetConfig={updateWidgetConfig}
                activeProfile={userProfile.activeProfile}
              />
            ) : null}
            </div>
          </Suspense>
        )}
      </div>
      </div>

      {profileModalOpen && (
        <Suspense fallback={<ModalLoading />}>
          <UserProfileModal
            open
            onClose={() => setProfileModalOpen(false)}
            profiles={userProfile.profiles}
            activeProfileId={userProfile.activeProfile?.id ?? null}
            onSetActive={userProfile.setActive}
            onUpsert={userProfile.upsert}
            onRemove={userProfile.remove}
          />
        </Suspense>
      )}
    </div>
  )
}

export default function App() {
  return (
    <ThemeProvider>
      <ThemedApp />
    </ThemeProvider>
  )
}
