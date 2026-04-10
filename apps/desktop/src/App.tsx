import { useState } from 'react'
import './index.css'
import { ChatPanel } from './components/chat/ChatPanel'
import { DesktopNavbar, type NavPage } from './components/layout/DesktopNavbar'
import { RightPanel } from './components/layout/RightPanel'
import { MetricsPanel } from './components/metrics/MetricsPanel'
import { useDesktopController } from './hooks/useDesktopController'

export default function App() {
  const [activePage, setActivePage] = useState<NavPage>('dashboard')

  const {
    connected,
    promptInput,
    setPromptInput,
    isGenerating,
    pendingActions,
    chatHistory,
    deviceWidgets,
    clearConfirm,
    chatEndRef,
    handleSend,
    handleQuickAction,
    clearAllWidgets,
    approveAction,
    clearChatHistory,
    handleRegenerate,
  } = useDesktopController()

  return (
    <>
      <DesktopNavbar connected={connected} activePage={activePage} onNavigate={setActivePage} />

      {activePage === 'metrics' ? (
        <MetricsPanel />
      ) : (
        <div className="flex flex-1 overflow-hidden">
          <ChatPanel
            connected={connected}
            chatHistory={chatHistory}
            isGenerating={isGenerating}
            hasPending={pendingActions.length > 0}
            promptInput={promptInput}
            setPromptInput={setPromptInput}
            handleSend={handleSend}
            clearChatHistory={clearChatHistory}
            chatEndRef={chatEndRef}
          />

          <RightPanel
            pendingActions={pendingActions}
            approveAction={approveAction}
            deviceWidgets={deviceWidgets}
            clearAllWidgets={clearAllWidgets}
            clearConfirm={clearConfirm}
            connected={connected}
            handleQuickAction={handleQuickAction}
            isGenerating={isGenerating}
            onRegenerate={handleRegenerate}
          />
        </div>
      )}
    </>
  )
}
