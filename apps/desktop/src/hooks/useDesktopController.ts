import { useEffect, useRef, useState } from 'react'
import type { WidgetSize } from 'shared-types'
import type { QuickAction, QuickActionResult, WidgetData } from '../types/desktop'
import { requestWidgetResize } from '../components/widget-studio/widgetStudioApi'
import { awaitSocketConfirmedResize, createResizeConfirmationManager } from '../components/widget-studio/widgetStudioState'
import { useSocketConnection } from './useSocketConnection'
import { useChatService } from './useChatService'
import { useUserProfile } from './useUserProfile'

import { SERVER_URL } from '../config'

export function useDesktopController() {
  const [deviceWidgets, setDeviceWidgets] = useState<WidgetData[]>([])
  const [currentColumns, setCurrentColumns] = useState<number>(2)
  const [clearConfirm, setClearConfirm] = useState(false)
  const resizeConfirmationsRef = useRef(createResizeConfirmationManager())

  const userProfile = useUserProfile()

  const handleLayoutUpdate = ({ widgets, columns }: { widgets: WidgetData[], columns: number }) => {
    setDeviceWidgets(widgets)
    setCurrentColumns(columns)

    resizeConfirmationsRef.current.confirm(widgets)
  }

  const { connected } = useSocketConnection(handleLayoutUpdate, userProfile.applySocketUpdate)

  useEffect(() => () => {
    resizeConfirmationsRef.current.cancelAll(new Error('Studio desmontado.'))
  }, [])

  const {
    chatHistory,
    promptInput,
    setPromptInput,
    isGenerating,
    pendingActions,
    chatEndRef,
    handleSend,
    handleStop,
    clearChatHistory,
    clearOperationLog,
    operationLog,
    settlePendingAction,
    addMessage,
    addOperation,
    thinkingStep,
    streamingContent,
    streamingMessageId,
  } = useChatService(setDeviceWidgets, deviceWidgets)

  const resizeWidget = async (widgetId: string, size: WidgetSize): Promise<QuickActionResult> => {
    const pending = resizeConfirmationsRef.current.begin(widgetId, size)
    if (!pending) {
      return { status: 'error', message: 'Já existe um redimensionamento em andamento para este widget.' }
    }

    try {
      await awaitSocketConfirmedResize(
        resizeConfirmationsRef.current,
        pending,
        requestWidgetResize(widgetId, size),
      )
      addOperation({
        operation: 'resize_widget',
        summary: `Widget redimensionado para ${size}`,
        timestamp: new Date().toISOString(),
      })
      return { status: 'success' }
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : 'Não foi possível redimensionar o widget.'
      return { status: 'error', message }
    }
  }

  const handleQuickAction = async (qa: QuickAction, label?: string, size?: WidgetSize): Promise<QuickActionResult> => {
    if (isGenerating) return { status: 'error', message: 'Aguarde a geração atual terminar.' }
    // Sem isto, um clique no chip só mexia no device — o chat ficava mudo e o
    // histórico de operações (RightPanel) era o único lugar que registrava o que
    // aconteceu. Espelha o mesmo variant/estilo das respostas normais do chat.
    // O retorno permite que a galeria mostre o resultado in-place, sem depender do chat.
    const friendly = label || qa.namespace
    try {
      const res = await fetch(`${SERVER_URL}/api/quick_action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(size ? { ...qa, size } : qa)
      })
      if (!res.ok) throw new Error(`Servidor respondeu ${res.status}`)
      const data = await res.json()
      if (data.status === 'duplicate') {
        addMessage({ role: 'model', content: data.message, variant: 'info' })
        return { status: 'duplicate', message: data.message }
      } else if (data.status === 'error') {
        addMessage({ role: 'model', content: data.message, isError: true, variant: 'error' })
        return { status: 'error', message: data.message }
      } else {
        setDeviceWidgets(data.layout.widgets)
        addMessage({ role: 'model', content: `${friendly} adicionado`, variant: 'success' })
        addOperation({
          operation: 'add_widget',
          summary: `${friendly} adicionado via ação rápida`,
          timestamp: new Date().toISOString(),
        })
        return { status: 'success' }
      }
    } catch (e: unknown) {
      const errorMsg = e instanceof Error ? e.message : 'Erro desconhecido'
      addMessage({ role: 'model', content: `Erro: ${errorMsg}`, isError: true, variant: 'error' })
      return { status: 'error', message: errorMsg }
    }
  }

  const removeWidget = async (widgetId: string, label?: string): Promise<QuickActionResult> => {
    const friendly = label || widgetId
    try {
      const res = await fetch(`${SERVER_URL}/api/widget/remove`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ widget_id: widgetId })
      })
      if (!res.ok) throw new Error(`Servidor respondeu ${res.status}`)
      const data = await res.json()
      if (data.status === 'error') {
        addMessage({ role: 'model', content: data.message, isError: true, variant: 'error' })
        return { status: 'error', message: data.message }
      }
      setDeviceWidgets(data.layout.widgets)
      addMessage({ role: 'model', content: `${friendly} removido`, variant: 'success' })
      addOperation({
        operation: 'remove_widget',
        summary: `${friendly} removido via galeria`,
        timestamp: new Date().toISOString(),
      })
      return { status: 'success' }
    } catch (e: unknown) {
      const errorMsg = e instanceof Error ? e.message : 'Erro desconhecido'
      addMessage({ role: 'model', content: `Erro ao remover: ${errorMsg}`, isError: true, variant: 'error' })
      return { status: 'error', message: errorMsg }
    }
  }

  const clearAllWidgets = async () => {
    if (!clearConfirm) {
      setClearConfirm(true)
      setTimeout(() => setClearConfirm(false), 3000)
      return
    }
    setClearConfirm(false)
    const emptyLayout = { version: '1.0', layout: { columns: currentColumns, widgets: [] } }
    try {
      const res = await fetch(`${SERVER_URL}/api/update_config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(emptyLayout)
      })
      if (res.ok) {
        setDeviceWidgets([])
        addOperation({
          operation: 'remove_widget',
          summary: 'Layout limpo',
          timestamp: new Date().toISOString(),
        })
      }
    } catch (e) {
      console.error('Clear all failed', e)
    }
  }

  const updateWidgetConfig = async (widgetId: string, config: Record<string, string | number | boolean>) => {
    const updatedWidgets = deviceWidgets.map(w =>
      w.id === widgetId ? { ...w, _config: config } : w
    )
    const payload = {
      version: '1.0',
      layout: { columns: currentColumns, widgets: updatedWidgets },
    }
    try {
      const res = await fetch(`${SERVER_URL}/api/update_config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (res.ok) setDeviceWidgets(updatedWidgets)
    } catch (e) {
      console.error('Config update failed', e)
    }
  }

  const handleRegenerate = (feedback: string) => {
    setPromptInput(`Regenere o widget dinâmico com este feedback: ${feedback}`)
  }

  const approveAction = async (id: string, approved: boolean) => {
    const action = pendingActions.find(a => a.id === id)
    if (!action) return false

    if (approved) {
      try {
        const res = await fetch(`${SERVER_URL}/api/widget-decisions/${encodeURIComponent(action.id)}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ decision: 'approved' }),
        })
        const response = await res.json().catch(() => ({})) as {
          layout?: { widgets?: WidgetData[] }
          message?: string
        }
        if (res.status === 409) {
          settlePendingAction(id, {
            status: 'discarded',
            message: response.message || `O painel mudou desde “${action.actionName}”. A proposta antiga foi descartada; faça o pedido novamente.`,
          })
          return false
        }
        if (!res.ok) {
          if (res.status === 410 || res.status >= 500) {
            settlePendingAction(id, {
              status: 'discarded',
              message: response.message || `Não foi possível concluir “${action.actionName}”. Gere a proposta novamente.`,
            })
            return false
          }
          throw new Error(response.message || `Servidor respondeu ${res.status}`)
        }

        setDeviceWidgets(response.layout?.widgets ?? action.layoutUpdate.layout.widgets)
        settlePendingAction(id, { status: 'approved', message: action.successMessage })
        addOperation({
          operation: action.operation ?? 'add_widget',
          summary: action.actionName,
          timestamp: new Date().toISOString(),
        })
        return true
      } catch (error) {
        const reason = error instanceof Error ? error.message : 'Erro desconhecido'
        addMessage({
          role: 'model',
          content: `Não consegui aplicar “${action.actionName}”: ${reason}. Você pode tentar aprovar novamente.`,
          isError: true,
          variant: 'error',
        })
        return false
      }
    } else {
      try {
        const res = await fetch(`${SERVER_URL}/api/widget-decisions/${encodeURIComponent(action.id)}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ decision: 'rejected' }),
        })
        const response = await res.json().catch(() => ({})) as { message?: string }
        if (!res.ok) throw new Error(response.message || `Servidor respondeu ${res.status}`)
        settlePendingAction(id, { status: 'rejected', actionName: action.actionName })
        return true
      } catch (error) {
        const reason = error instanceof Error ? error.message : 'Erro desconhecido'
        addMessage({
          role: 'model',
          content: `Não consegui registrar a decisão sobre “${action.actionName}”: ${reason}. Você pode tentar novamente.`,
          isError: true,
          variant: 'error',
        })
        return false
      }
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
    currentColumns,
    clearConfirm,
    chatEndRef,
    handleSend,
    handleStop,
    handleQuickAction,
    resizeWidget,
    removeWidget,
    clearAllWidgets,
    approveAction,
    clearChatHistory,
    handleRegenerate,
    updateWidgetConfig,
    thinkingStep,
    streamingContent,
    streamingMessageId,
    operationLog,
    userProfile,
    clearOperationLog,
  }
}
