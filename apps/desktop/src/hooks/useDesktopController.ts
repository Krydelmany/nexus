import { useState } from 'react'
import type { QuickAction, WidgetData } from '../types/desktop'
import { useSocketConnection } from './useSocketConnection'
import { useChatService } from './useChatService'

const SERVER_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://localhost:8000'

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
    removePendingByDecisionId,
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

  const approveAction = async (id: string, approved: boolean) => {
    const action = pendingActions.find(a => a.id === id)
    removePendingAction(id)

    if (!action) return

    if (action.kind === 'layout_full_option') {
      try {
        const res = await fetch(`${SERVER_URL}/api/layout_full_decision`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            decision_id: action.decisionId,
            accepted: approved,
            option_id: action.optionId,
            strategy: action.strategy,
            target_columns: action.targetColumns,
            remove_widget_id: action.removeWidgetId,
            remove_widget_label: action.removeWidgetLabel,
            layout_update: approved ? action.layoutUpdate : undefined,
          })
        })

        const data = await res.json()
        if (!res.ok || data.status === 'error') {
          addMessage({ role: 'model', content: `⚠️ ${data.message || 'Falha ao processar decisão de layout.'}`, isError: true })
          return
        }

        if (approved) {
          if (data.layout?.widgets) setDeviceWidgets(data.layout.widgets)
          if (action.decisionId) removePendingByDecisionId(action.decisionId)
          addMessage({ role: 'model', content: `✅ ${action.actionName}` })
        } else {
          addMessage({ role: 'model', content: `✕ Opção descartada: ${action.actionName}` })
        }
      } catch (e) {
        console.error('Layout full decision failed', e)
        addMessage({ role: 'model', content: '⚠️ Erro ao registrar decisão de layout.', isError: true })
      }
      return
    }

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
  }
}
