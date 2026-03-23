import './index.css'
import { ChatPanel } from './components/chat/ChatPanel'
import { DesktopNavbar } from './components/layout/DesktopNavbar'
import { RightPanel } from './components/layout/RightPanel'
import { useDesktopController } from './hooks/useDesktopController'

export default function App() {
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
  } = useDesktopController()

  return (
    <>
      <DesktopNavbar connected={connected} />

      <div className="flex flex-1 overflow-hidden">
        <ChatPanel
          connected={connected}
          chatHistory={chatHistory}
          isGenerating={isGenerating}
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
        />
      </div>
    </>
  )
}
