import { useState } from 'react'
import './index.css'
import { ThemeProvider, useTheme } from './contexts/ThemeContext'
import { ChatPanel } from './components/chat/ChatPanel'
import { Sidebar } from './components/layout/Sidebar'
import { RightPanel } from './components/layout/RightPanel'
import { MetricsPanel } from './components/metrics/MetricsPanel'
import { SkinsGallery } from './components/skins/SkinsGallery'
import { WidgetGallery } from './components/gallery/WidgetGallery'
import { UserProfileModal } from './components/profile/UserProfileModal'
import { useDesktopController } from './hooks/useDesktopController'
import type { NavPage } from './types/desktop'

function ThemedApp() {
  const { T, themeKey } = useTheme()
  const [activePage, setActivePage] = useState<NavPage>('dashboard')
  const [profileModalOpen, setProfileModalOpen] = useState(false)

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
          connected={connected}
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
        {activePage === 'metrics' ? (
          <div style={{ flex: 1, background: 'transparent', overflow: 'hidden' }}>
            <MetricsPanel />
          </div>
        ) : activePage === 'skins' ? (
          <div style={{ flex: 1, background: 'transparent', overflow: 'hidden', display: 'flex' }}>
            <SkinsGallery deviceWidgets={deviceWidgets} />
          </div>
        ) : activePage === 'widgets' ? (
          <div style={{ flex: 1, background: 'transparent', overflow: 'hidden', display: 'flex' }}>
            <WidgetGallery
              handleQuickAction={handleQuickAction}
              removeWidget={removeWidget}
              deviceWidgets={deviceWidgets}
              isGenerating={isGenerating}
            />
          </div>
        ) : (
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
              handleQuickAction={async (qa, label) => { await handleQuickAction(qa, label) }}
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
              clearAllWidgets={clearAllWidgets}
              clearConfirm={clearConfirm}
              connected={connected}
              onRegenerate={handleRegenerate}
              updateWidgetConfig={updateWidgetConfig}
            />
          </>
        )}
      </div>
      </div>

      <UserProfileModal
        open={profileModalOpen}
        onClose={() => setProfileModalOpen(false)}
        profiles={userProfile.profiles}
        activeProfileId={userProfile.activeProfile?.id ?? null}
        onSetActive={userProfile.setActive}
        onUpsert={userProfile.upsert}
        onRemove={userProfile.remove}
      />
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
