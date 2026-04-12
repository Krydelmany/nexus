import { useState } from 'react'
import './index.css'
import { ThemeProvider, useTheme } from './contexts/ThemeContext'
import { ChatPanel } from './components/chat/ChatPanel'
import { Sidebar } from './components/layout/Sidebar'
import { RightPanel } from './components/layout/RightPanel'
import { MetricsPanel } from './components/metrics/MetricsPanel'
import { useDesktopController } from './hooks/useDesktopController'
import type { NavPage } from './types/desktop'

function ThemedApp() {
  const { T, themeKey } = useTheme()
  const [activePage, setActivePage] = useState<NavPage>('dashboard')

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
    handleQuickAction,
    clearAllWidgets,
    approveAction,
    clearChatHistory,
    handleRegenerate,
    updateWidgetConfig,
    thinkingStep,
    streamingContent,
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
      <Sidebar active={activePage} setActive={setActivePage} connected={connected} />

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
        ) : (
          <>
            <ChatPanel
              connected={connected}
              chatHistory={chatHistory}
              isGenerating={isGenerating}
              promptInput={promptInput}
              setPromptInput={setPromptInput}
              handleSend={handleSend}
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
