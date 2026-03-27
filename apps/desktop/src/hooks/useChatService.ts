import { useEffect, useRef, useState } from 'react'
import type { ChatMessage, PendingWidget, WidgetData } from '../types/desktop'
import type { ConfigUpdatePayload, Widget } from 'shared-types'

const SERVER_URL = 'http://localhost:8000'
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
    if (!promptInput.trim() || isGenerating) return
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

      const data = await res.json()

      if (data.error) {
        setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ ${data.error}`, isError: true }])
        return
      }

      const allWidgets = data.generated_widgets || (data.generated_widget ? [data.generated_widget] : null)

      const computedLayout = data.resulting_layout || (allWidgets ? {
        version: '1.0',
        layout: { columns: 2, widgets: allWidgets }
      } : null)

      if (!computedLayout) {
        if (data.text_response) {
          setChatHistory(prev => [...prev, { role: 'model', content: data.text_response }])
        }
        return
      }

      const summary = buildActionSummary(data, allWidgets)
      const pendingId = String(Date.now())

      if (data.text_response) {
        const hasPending = !!allWidgets && !data.auto_approve
        setChatHistory(prev => [...prev, {
          role: 'model',
          content: data.text_response,
          type: hasPending ? ('widget' as const) : undefined,
          widgetName: hasPending ? summary : undefined,
          pendingId: hasPending ? pendingId : undefined,
        }])
      }

      if (allWidgets && allWidgets.length > 0 && !data.text_response) {
        const hasPending = !data.auto_approve
        setChatHistory(prev => [...prev, {
          role: 'model',
          content: buildWidgetAutoMsg(data, allWidgets),
          type: 'widget' as const,
          widgetName: summary,
          pendingId: hasPending ? pendingId : undefined,
        }])
      }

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
          id: pendingId,
          actionName: summary,
          layoutUpdate: computedLayout,
          timestamp: new Date().toISOString(),
          operation: data.operation,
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
    addMessage,
  }
}
