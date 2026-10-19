import { useEffect, useRef, useState } from 'react'
import type { Widget, WidgetSize } from 'shared-types'
import type { QuickAction, QuickActionResult, ClearAllWidgetsResult, WidgetData } from '../types/desktop'
import {
  requestApplySkin,
  requestClearSkin,
  requestWidgetConfig,
  requestWidgetMove,
  requestWidgetResize,
} from '../components/widget-studio/widgetStudioApi'
import {
  awaitSocketConfirmedLayout,
  awaitSocketConfirmedResize,
  CLEAR_CONFIRM_WINDOW_MS,
  createLayoutConfirmationManager,
  createResizeConfirmationManager,
} from '../components/widget-studio/widgetStudioState'
import { useSocketConnection } from './useSocketConnection'
import { useChatService } from './useChatService'
import { useUserProfile } from './useUserProfile'
import { quickActionConfirmation } from '../components/chat/quickActionFeedback'
import { layoutRevision } from '../components/widget-studio/widgetStudioState'

import { SERVER_URL } from '../config'

function widgetSkinHtml(widget: Widget): string | undefined {
  return '_skin_html' in widget && typeof widget._skin_html === 'string'
    ? widget._skin_html
    : undefined
}

export function useDesktopController() {
  const [deviceWidgets, setDeviceWidgets] = useState<WidgetData[]>([])
  const [currentColumns, setCurrentColumns] = useState<number>(2)
  const [clearConfirm, setClearConfirm] = useState(false)
  const resizeConfirmationsRef = useRef(createResizeConfirmationManager())
  const layoutConfirmationsRef = useRef(createLayoutConfirmationManager())

  const userProfile = useUserProfile()

  const handleLayoutUpdate = ({ widgets, columns }: { widgets: WidgetData[], columns: number }) => {
    setDeviceWidgets(widgets)
    setCurrentColumns(columns)

    resizeConfirmationsRef.current.confirm(widgets)
    layoutConfirmationsRef.current.confirm(widgets, columns)
  }

  const { connected, deviceConnected } = useSocketConnection(handleLayoutUpdate, userProfile.applySocketUpdate)

  useEffect(() => () => {
    resizeConfirmationsRef.current.cancelAll(new Error('Studio desmontado.'))
    layoutConfirmationsRef.current.cancelAll(new Error('Studio desmontado.'))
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

  const awaitLayoutMutation = async <T,>(
    key: string,
    matches: (widgets: Widget[], columns: number) => boolean,
    request: () => Promise<T>,
  ): Promise<T> => {
    const pending = layoutConfirmationsRef.current.begin(key, matches)
    if (!pending) throw new Error('Já existe uma alteração em andamento para este widget.')
    return awaitSocketConfirmedLayout(
      layoutConfirmationsRef.current,
      pending,
      Promise.resolve().then(request),
    )
  }

  const requestStudioMutation = async (path: string, body?: unknown) => {
    const res = await fetch(`${SERVER_URL}${path}`, {
      method: 'POST',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    let data: { status?: string; message?: string; layout?: { widgets?: Widget[] } } = {}
    try {
      data = await res.json()
    } catch {
      throw new Error(`Servidor respondeu ${res.status}`)
    }
    if (!res.ok || data.status === 'error') throw new Error(data.message ?? `Servidor respondeu ${res.status}`)
    return data
  }

  const handleQuickAction = async (
    qa: QuickAction,
    label?: string,
    size?: WidgetSize,
    feedback: 'status' | 'assistant' = 'status',
  ): Promise<QuickActionResult> => {
    if (isGenerating) return { status: 'error', message: 'Aguarde a geração atual terminar.' }
    // Sem isto, um clique no chip só mexia no device — o chat ficava mudo e o
    // histórico de operações (RightPanel) era o único lugar que registrava o que
    // aconteceu. Espelha o mesmo variant/estilo das respostas normais do chat.
    // O retorno permite que a galeria mostre o resultado in-place, sem depender do chat.
    const friendly = label || qa.namespace
    const existingIds = new Set(deviceWidgets.map(widget => widget.id))
    let duplicate = false
    try {
      const data = await awaitLayoutMutation(
        `add:${qa.namespace}`,
        widgets => widgets.some(widget => !existingIds.has(widget.id)),
        () => fetch(`${SERVER_URL}/api/quick_action`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(size ? { ...qa, size } : qa),
        }).then(async res => {
          const data = await res.json() as { status?: string; message?: string; layout?: { widgets?: Widget[] } }
          if (!res.ok || data.status === 'error' || data.status === 'duplicate') {
            duplicate = data.status === 'duplicate'
            throw new Error(data.message ?? `Servidor respondeu ${res.status}`)
          }
          return data
        }),
      )
      const widgetId = data.layout?.widgets?.find(widget => !existingIds.has(widget.id))?.id
      addMessage(feedback === 'assistant'
        ? { role: 'model', content: quickActionConfirmation(friendly) }
        : { role: 'model', content: `${friendly} adicionado`, variant: 'success' })
      addOperation({
        operation: 'add_widget',
        summary: `${friendly} adicionado via ação rápida`,
        timestamp: new Date().toISOString(),
      })
      return { status: 'success', widgetId }
    } catch (e: unknown) {
      const errorMsg = e instanceof Error ? e.message : 'Erro desconhecido'
      addMessage({ role: 'model', content: errorMsg, isError: !duplicate, variant: duplicate ? 'info' : 'error' })
      return { status: duplicate ? 'duplicate' : 'error', message: errorMsg }
    }
  }

  const removeWidget = async (widgetId: string, label?: string): Promise<QuickActionResult> => {
    const friendly = label || widgetId
    try {
      await awaitLayoutMutation(
        `remove:${widgetId}`,
        widgets => !widgets.some(widget => widget.id === widgetId),
        () => requestStudioMutation('/api/widget/remove', { widget_id: widgetId }),
      )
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

  const moveWidget = async (
    widgetId: string,
    gridColumn: number,
    gridRow: number,
  ): Promise<QuickActionResult> => {
    try {
      await awaitLayoutMutation(
        `move:${widgetId}`,
        widgets => widgets.some(widget => (
          widget.id === widgetId
          && widget.gridColumn === gridColumn
          && widget.gridRow === gridRow
        )),
        () => requestWidgetMove(widgetId, gridColumn, gridRow),
      )
      addOperation({
        operation: 'move_widget',
        summary: 'Widget movido no dispositivo',
        timestamp: new Date().toISOString(),
      })
      return { status: 'success' }
    } catch (error) {
      return { status: 'error', message: error instanceof Error ? error.message : 'Não foi possível mover o widget.' }
    }
  }

  const applySkin = async (skinId: string, widgetId: string): Promise<QuickActionResult> => {
    const previousSkin = deviceWidgets.find(widget => widget.id === widgetId)
    const previousSkinHtml = previousSkin ? widgetSkinHtml(previousSkin) : undefined
    try {
      await awaitLayoutMutation(
        `apply-skin:${widgetId}`,
        widgets => widgets.some(widget => widget.id === widgetId && widgetSkinHtml(widget) !== previousSkinHtml),
        () => requestApplySkin(skinId, widgetId),
      )
      return { status: 'success' }
    } catch (error) {
      return { status: 'error', message: error instanceof Error ? error.message : 'Não foi possível aplicar a skin.' }
    }
  }

  const clearSkin = async (widgetId: string): Promise<QuickActionResult> => {
    try {
      await awaitLayoutMutation(
        `clear-skin:${widgetId}`,
        widgets => widgets.some(widget => widget.id === widgetId && !widgetSkinHtml(widget)),
        () => requestClearSkin(widgetId),
      )
      return { status: 'success' }
    } catch (error) {
      return { status: 'error', message: error instanceof Error ? error.message : 'Não foi possível restaurar a aparência nativa.' }
    }
  }

  const restoreHistory = async (path: '/api/layout/rollback' | '/api/layout/redo') => {
    // Assinatura estrutural: um tick (relógio, CPU) não pode "confirmar" um desfazer
    // que o backend ainda não aplicou.
    const before = layoutRevision(deviceWidgets)
    const beforeColumns = currentColumns
    try {
      await awaitLayoutMutation(
        `history:${path}`,
        (widgets, columns) => layoutRevision(widgets) !== before || columns !== beforeColumns,
        () => requestStudioMutation(path),
      )
      return { status: 'success' as const }
    } catch (error) {
      return { status: 'error' as const, message: error instanceof Error ? error.message : 'Não foi possível restaurar o layout.' }
    }
  }

  // O painel lateral não tem confirmação própria: o 1º clique arma aqui.
  // O estúdio confirma na própria UI e passa confirmed:true para o 2º clique
  // executar de imediato — sem empilhar duas confirmações (o que exigia três
  // cliques e ainda mandava "Painel limpo." no clique do meio).
  const clearAllWidgets = async (options?: { confirmed?: boolean }): Promise<ClearAllWidgetsResult> => {
    if (!options?.confirmed) {
      if (!clearConfirm) {
        setClearConfirm(true)
        setTimeout(() => setClearConfirm(false), CLEAR_CONFIRM_WINDOW_MS)
        return { status: 'armed' }
      }
      setClearConfirm(false)
    }
    try {
      await requestStudioMutation('/api/update_config', {
        version: '1.0',
        layout: { columns: currentColumns, widgets: [] },
      })
      setDeviceWidgets([])
      addOperation({
        operation: 'remove_widget',
        summary: 'Layout limpo',
        timestamp: new Date().toISOString(),
      })
      return { status: 'cleared' }
    } catch (error) {
      console.error('Clear all failed', error)
      return {
        status: 'error',
        message: error instanceof Error ? error.message : 'Não foi possível limpar o painel.',
      }
    }
  }

  const updateWidgetConfig = async (widgetId: string, config: Record<string, string | number | boolean>) => {
    try {
      await awaitLayoutMutation(
        `config:${widgetId}`,
        widgets => widgets.some(widget => (
          widget.id === widgetId
          && '_config' in widget
          && JSON.stringify(widget._config) === JSON.stringify(config)
        )),
        () => requestWidgetConfig(widgetId, config),
      )
    } catch (error) {
      throw new Error(error instanceof Error ? error.message : 'Não foi possível atualizar o conteúdo do widget.')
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
        settlePendingAction(id, {
          status: 'approved', message: action.successMessage, modelContent: action.historyEntryApproved,
        })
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
        settlePendingAction(id, {
          status: 'rejected', actionName: action.actionName, modelContent: action.historyEntryRejected,
        })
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
    undoLayout: () => restoreHistory('/api/layout/rollback'),
    redoLayout: () => restoreHistory('/api/layout/redo'),
    clearAllWidgets,
    approveAction,
    clearChatHistory,
    handleRegenerate,
    updateWidgetConfig,
    thinkingStep,
    streamingContent,
    streamingMessageId,
    userProfile,
  }
}
