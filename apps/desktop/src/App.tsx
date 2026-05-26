import { useState } from 'react'
import './index.css'
import { ThemeProvider, useTheme } from './contexts/ThemeContext'
import { ChatPanel } from './components/chat/ChatPanel'
import { Sidebar } from './components/layout/Sidebar'
import { RightPanel } from './components/layout/RightPanel'
import { MetricsPanel } from './components/metrics/MetricsPanel'
import { SkinsGallery } from './components/skins/SkinsGallery'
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
    clearAllWidgets,
    approveAction,
    clearChatHistory,
    handleRegenerate,
    updateWidgetConfig,
    thinkingStep,
    streamingContent,
    userProfile,
  } = useDesktopController()

  return (
    <div style={{
      width: '100vw',
      height: '100vh',
      background: T.bg,
      display: 'flex',
      overflow: 'hidden',
      transition: 'background 0.4s ease',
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
          <div style={{ flex: 1, background: T.bg, overflow: 'hidden' }}>
            <MetricsPanel />
          </div>
        ) : activePage === 'skins' ? (
          <div style={{ flex: 1, background: T.bg, overflow: 'hidden', display: 'flex' }}>
            <SkinsGallery deviceWidgets={deviceWidgets} />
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
              handleQuickAction={handleQuickAction}
              pendingActions={pendingActions}
              approveAction={approveAction}
              deviceWidgets={deviceWidgets}
              thinkingStep={thinkingStep}
              streamingContent={streamingContent}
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
