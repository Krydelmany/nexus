import { Suspense, lazy, useEffect, useLayoutEffect, useState } from 'react'
import './index.css'
import { ThemeProvider, useTheme } from './contexts/ThemeContext'
import { ChatPanel } from './components/chat/ChatPanel'
import { Sidebar } from './components/layout/Sidebar'
import { RightPanel } from './components/layout/RightPanel'
import { useDesktopController } from './hooks/useDesktopController'
import type { NavPage } from './types/desktop'

const MetricsPanel = lazy(() => import('./components/metrics/MetricsPanel').then(module => ({
  default: module.MetricsPanel,
})))
const SkinsGallery = lazy(() => import('./components/skins/SkinsGallery').then(module => ({
  default: module.SkinsGallery,
})))
const WidgetGallery = lazy(() => import('./components/gallery/WidgetGallery').then(module => ({
  default: module.WidgetGallery,
})))
const UserProfileModal = lazy(() => import('./components/profile/UserProfileModal').then(module => ({
  default: module.UserProfileModal,
})))
const SettingsPanel = lazy(() => import('./components/settings/SettingsPanel').then(module => ({
  default: module.SettingsPanel,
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
    removeWidget,
    clearAllWidgets,
    approveAction,
    clearChatHistory,
    handleRegenerate,
    updateWidgetConfig,
    thinkingStep,
    streamingContent,
    streamingMessageId,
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
      {/* iOS/macOS Vibrant Mesh Background */}
      <div style={{
        position: 'absolute', top: '-10%', left: '-10%', width: '50vw', height: '50vw',
        background: T.violetG, filter: 'blur(100px)', borderRadius: '50%', zIndex: 0,
        opacity: 0.8,
        pointerEvents: 'none',
      }} />
      <div style={{
        position: 'absolute', bottom: '-20%', right: '-10%', width: '60vw', height: '60vw',
        background: T.cyanG, filter: 'blur(120px)', borderRadius: '50%', zIndex: 0,
        opacity: 0.6,
        pointerEvents: 'none',
      }} />

      {/* Main UI Layer */}
      <div className="acrylic-panel" style={{
        flex: 1, zIndex: 1, display: 'flex', width: '100%', height: '100%'
      }}>
        <Sidebar
          active={activePage}
          setActive={setActivePage}
          activeProfile={userProfile.activeProfile}
          onOpenProfile={() => setProfileModalOpen(true)}
        />

        <div
          key={themeKey}
          style={{
            flex: 1,
            display: 'flex',
            overflow: 'hidden',
            animation: 'themeIn 0.3s ease',
          }}
        >
        {activePage === 'dashboard' ? (
          <>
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
              onRegenerate={handleRegenerate}
              updateWidgetConfig={updateWidgetConfig}
              showPreviewGrid={showPreviewGrid}
            />
          </>
        ) : (
          <Suspense fallback={<PageLoading />}>
            {activePage === 'metrics' ? (
              <div style={{ flex: 1, background: 'transparent', overflow: 'hidden' }}>
                <MetricsPanel />
              </div>
            ) : activePage === 'skins' ? (
              <div style={{ flex: 1, background: 'transparent', overflow: 'hidden', display: 'flex' }}>
                <SkinsGallery deviceWidgets={deviceWidgets} />
              </div>
            ) : activePage === 'settings' ? (
              <SettingsPanel
                showPreviewGrid={showPreviewGrid}
                onShowPreviewGridChange={setShowPreviewGrid}
              />
            ) : (
              <div style={{ flex: 1, background: 'transparent', overflow: 'hidden', display: 'flex' }}>
                <WidgetGallery
                  handleQuickAction={handleQuickAction}
                  removeWidget={removeWidget}
                  deviceWidgets={deviceWidgets}
                  isGenerating={isGenerating}
                />
              </div>
            )}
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
