import { useEffect, useRef, useState } from 'react'
import type { ChatMessage, PendingWidget, WidgetData } from '../types/desktop'
import type { ConfigUpdatePayload, Widget } from 'shared-types'

const SERVER_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://localhost:8000'
const CHAT_HISTORY_LIMIT = 20

const OP_ICONS: Record<string, string> = {
  add_widget: '+',
  update_widget: '✏',
  remove_widget: '✕',
  reorder_widget: '↕',
}

interface ChatResponseData {
  error?: string
  text_response?: string
  generated_widget?: Widget
  generated_widgets?: Widget[]
  resulting_layout?: ConfigUpdatePayload
  plugin_namespace?: string
  action?: string
  operation?: string
  operation_summary?: string
  auto_approve?: boolean
  decision_required?: boolean
  decision_type?: 'layout_full'
  layout_full_decision?: {
    decision_id: string
    options: Array<{
      id: string
      title: string
      strategy: 'remove_widget' | 'increase_columns'
      target_columns?: number
      remove_widget_id?: string
      remove_widget_label?: string
      layout_update: ConfigUpdatePayload
    }>
  }
}

function buildWidgetAutoMsg(data: ChatResponseData, allWidgets: Widget[]): string {
  if (data.generated_widgets) {
    return `✅ ${allWidgets.length} widgets de mídia gerados (Volume, Play/Pause, Anterior, Próxima)`
  }
  const w = allWidgets[0]
  if (w.type === 'timer') return `✅ Timer criado: ${w.label} (${w.duration}s, modo ${w.mode})`
  if (w.type === 'text' && data.plugin_namespace === 'system_stats') return `✅ Monitor de sistema gerado.`
  if (w.type === 'slider') return `✅ Controle gerado: ${w.label}`
  if (w.type === 'stat') {
    const statWidget = w as Widget & { _source_plugin?: string; interval?: number }
    if (data.plugin_namespace === 'weather' || statWidget._source_plugin === 'weather') {
      return `✅ Widget de clima criado: ${w.label}`
    }
    return `✅ Monitor HTTP criado: ${w.label} (atualiza a cada ${statWidget.interval}s)`
  }
  return `✅ Widget gerado: ${w.label || w.type}`
}

function buildActionSummary(data: ChatResponseData, allWidgets: Widget[] | null): string {
  if (data.operation && data.operation_summary) {
    const icon = OP_ICONS[data.operation] || '•'
    return `${icon} ${data.operation_summary}`
  }
  if (data.generated_widgets) {
    return `🎵 Painel de Mídia Completo (${allWidgets!.length} widgets)`
  }
  const w = allWidgets?.[0]
  if (data.plugin_namespace === 'timer' && w && w.type === 'timer') {
    return `Timer de ${w.duration || 0}s - modo ${w.mode || 'countdown'}`
  }
  if (data.plugin_namespace === 'system_stats') return 'Monitor de Performance (CPU/RAM)'
  if (data.plugin_namespace === 'media') return `Controle de Mídia - ${w?.label || data.action}`
  if (data.plugin_namespace === 'http_monitor' && w && w.type === 'stat') {
    return `📡 ${w.label} (a cada ${w.interval}s)`
  }
  if (w) return `Widget: ${w.label || w.type || 'desconhecido'}`
  return `Ação: ${data.plugin_namespace}.${data.action}`
}

export function useChatService(onWidgetsUpdated: (widgets: WidgetData[]) => void) {
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([])
  const [promptInput, setPromptInput] = useState('')
  const [isGenerating, setIsGenerating] = useState(false)
  const [pendingActions, setPendingActions] = useState<PendingWidget[]>([])
  const chatEndRef = useRef<HTMLDivElement>(null)
  const onWidgetsUpdatedRef = useRef(onWidgetsUpdated)

  useEffect(() => {
    onWidgetsUpdatedRef.current = onWidgetsUpdated
  }, [onWidgetsUpdated])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chatHistory, isGenerating])

  const handleSend = async () => {
    if (!promptInput.trim() || isGenerating || pendingActions.length > 0) return
    const userMsg = promptInput.trim()
    setPromptInput('')

    const updatedHistory = [...chatHistory, { role: 'user' as const, content: userMsg }]
    setChatHistory(updatedHistory)
    setIsGenerating(true)

    try {
      const cleanHistory = updatedHistory
        .filter(msg => !msg.isError)
        .slice(-CHAT_HISTORY_LIMIT)

      const res = await fetch(`${SERVER_URL}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ history: cleanHistory.map(({ role, content }) => ({ role, content })) })
      })

      if (!res.ok) {
        setChatHistory(prev => [...prev, { role: 'model', content: '⚠️ Falha na comunicação com o servidor.', isError: true }])
        return
      }

      const data: ChatResponseData = await res.json()

      if (data.error) {
        setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ ${data.error}`, isError: true }])
        return
      }

      const modelText = data.text_response
      if (typeof modelText === 'string' && modelText.length > 0) {
        setChatHistory(prev => [...prev, { role: 'model', content: modelText }])
      }

      if (
        data.decision_required &&
        data.decision_type === 'layout_full' &&
        data.layout_full_decision?.options?.length
      ) {
        const decisionId = data.layout_full_decision.decision_id
        const decisionOptions = data.layout_full_decision.options.map((option) => ({
          id: `${decisionId}_${option.id}`,
          actionName: option.title,
          layoutUpdate: option.layout_update,
          timestamp: new Date().toISOString(),
          operation: 'layout_full_option' as const,
          kind: 'layout_full_option' as const,
          decisionId,
          optionId: option.id,
          strategy: option.strategy,
          targetColumns: option.target_columns,
          removeWidgetId: option.remove_widget_id,
          removeWidgetLabel: option.remove_widget_label,
        }))

        setPendingActions(prev => [
          ...prev.filter(a => a.decisionId !== decisionId),
          ...decisionOptions,
        ])
        return
      }

      const allWidgets = data.generated_widgets || (data.generated_widget ? [data.generated_widget] : null)
      const computedLayout = data.resulting_layout || (allWidgets ? {
        version: '1.0',
        layout: { columns: 2, widgets: allWidgets }
      } : null)

      if (!computedLayout) return

      if (allWidgets && allWidgets.length > 0 && !data.text_response) {
        setChatHistory(prev => [...prev, { role: 'model', content: buildWidgetAutoMsg(data, allWidgets) }])
      }

      const summary = buildActionSummary(data, allWidgets)

      if (data.auto_approve) {
        try {
          const updateRes = await fetch(`${SERVER_URL}/api/update_config`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(computedLayout)
          })
          if (updateRes.ok) {
            onWidgetsUpdatedRef.current(computedLayout.layout.widgets)
            if (!data.text_response && data.operation_summary && data.operation !== 'add_widget') {
              setChatHistory(prev => [...prev, { role: 'model', content: `✅ ${data.operation_summary}` }])
            }
          }
        } catch (e) {
          console.error('Auto-approve failed', e)
        }
      } else {
        setPendingActions(prev => [{
          id: String(Date.now()),
          actionName: summary,
          layoutUpdate: computedLayout,
          timestamp: new Date().toISOString(),
          operation: data.operation as PendingWidget['operation'],
        }, ...prev])
      }
    } catch (e: unknown) {
      const errorMsg = e instanceof Error ? e.message : 'Erro desconhecido'
      setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ Erro de conexão: ${errorMsg}`, isError: true }])
    } finally {
      setIsGenerating(false)
    }
  }

  const removePendingAction = (id: string) => {
    setPendingActions(prev => prev.filter(a => a.id !== id))
  }

  const removePendingByDecisionId = (decisionId: string) => {
    setPendingActions(prev => prev.filter(a => a.decisionId !== decisionId))
  }

  const addMessage = (msg: ChatMessage) => {
    setChatHistory(prev => [...prev, msg])
  }

  const clearChatHistory = () => setChatHistory([])

  return {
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
  }
}
