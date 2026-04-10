import { useState } from 'react'
import type { QuickAction, WidgetData } from '../types/desktop'
import { useSocketConnection } from './useSocketConnection'
import { useChatService } from './useChatService'

import { SERVER_URL } from '../config'

export function useDesktopController() {
  const [deviceWidgets, setDeviceWidgets] = useState<WidgetData[]>([])
  const [clearConfirm, setClearConfirm] = useState(false)

  const { connected } = useSocketConnection(setDeviceWidgets)

  const {
    chatHistory,
    promptInput,
    setPromptInput,
    isGenerating,
    pendingActions,
    chatEndRef,
    handleSend,
    clearChatHistory,
    removePendingAction,
    addMessage,
  } = useChatService(setDeviceWidgets)

  const handleQuickAction = async (qa: QuickAction) => {
    if (isGenerating) return
    try {
      const res = await fetch(`${SERVER_URL}/api/quick_action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(qa)
      })
      const data = await res.json()
      if (data.status === 'duplicate') {
        addMessage({ role: 'model', content: `ℹ️ ${data.message}` })
      } else if (data.status === 'error') {
        addMessage({ role: 'model', content: `⚠️ ${data.message}`, isError: true })
      } else {
        setDeviceWidgets(data.layout.widgets)
      }
    } catch (e: unknown) {
      const errorMsg = e instanceof Error ? e.message : 'Erro desconhecido'
      addMessage({ role: 'model', content: `⚠️ Erro: ${errorMsg}`, isError: true })
    }
  }

  const clearAllWidgets = async () => {
    if (!clearConfirm) {
      setClearConfirm(true)
      setTimeout(() => setClearConfirm(false), 3000)
      return
    }
    setClearConfirm(false)
    const emptyLayout = { version: '1.0', layout: { columns: 2, widgets: [] } }
    try {
      const res = await fetch(`${SERVER_URL}/api/update_config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(emptyLayout)
      })
      if (res.ok) setDeviceWidgets([])
    } catch (e) {
      console.error('Clear all failed', e)
    }
  }

  const handleRegenerate = (feedback: string) => {
    // Remove qualquer pending action dinâmica e preenche o chat com o feedback
    setPromptInput(`Regenere o widget dinâmico com este feedback: ${feedback}`)
  }

  const approveAction = async (id: string, approved: boolean) => {
    const action = pendingActions.find(a => a.id === id)
    removePendingAction(id)

    if (!action) return

    if (approved) {
      try {
        const res = await fetch(`${SERVER_URL}/api/update_config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(action.layoutUpdate)
        })
        if (res.ok) {
          setDeviceWidgets(action.layoutUpdate.layout.widgets)
          addMessage({ role: 'model', content: `✅ ${action.actionName}` })
        }
      } catch (e) {
        console.error('Failed to push update', e)
      }
    } else {
      // Registra a rejeição no histórico para o LLM não reprocessar o pedido
      addMessage({ role: 'model', content: `✕ Ação cancelada: ${action.actionName}` })
    }
  }

  return {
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
  }
}
