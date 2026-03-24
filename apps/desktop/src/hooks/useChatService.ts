import { useEffect, useRef, useState } from 'react'
import type { ChatMessage, PendingWidget } from '../types/desktop'

const SERVER_URL = 'http://localhost:8000'
const CHAT_HISTORY_LIMIT = 20

const OP_ICONS: Record<string, string> = {
  add_widget: '+',
  update_widget: '✏',
  remove_widget: '✕',
  reorder_widget: '↕',
}

function buildWidgetAutoMsg(data: any, allWidgets: any[]): string {
  if (data.generated_widgets) {
    return `✅ ${allWidgets.length} widgets de mídia gerados (Volume, Play/Pause, Anterior, Próxima)`
  }
  const w = allWidgets[0]
  if (w.type === 'timer') return `✅ Timer criado: ${w.label} (${w.duration}s, modo ${w.mode})`
  if (w.type === 'text' && data.plugin_namespace === 'system_stats') return `✅ Monitor de sistema gerado.`
  if (w.type === 'slider') return `✅ Controle gerado: ${w.label}`
  if (w.type === 'stat' && (data.plugin_namespace === 'weather' || w._source_plugin === 'weather')) return `✅ Widget de clima criado: ${w.label}`
  if (w.type === 'stat') return `✅ Monitor HTTP criado: ${w.label} (atualiza a cada ${w.interval}s)`
  return `✅ Widget gerado: ${w.label || w.type}`
}

function buildActionSummary(data: any, allWidgets: any[] | null): string {
  if (data.operation && data.operation_summary) {
    const icon = OP_ICONS[data.operation] || '•'
    return `${icon} ${data.operation_summary}`
  }
  if (data.generated_widgets) {
    return `🎵 Painel de Mídia Completo (${allWidgets!.length} widgets)`
  }
  const w = allWidgets?.[0]
  if (data.plugin_namespace === 'timer' && w) return `Timer de ${w.duration || 0}s - modo ${w.mode || 'countdown'}`
  if (data.plugin_namespace === 'system_stats') return 'Monitor de Performance (CPU/RAM)'
  if (data.plugin_namespace === 'media') return `Controle de Mídia - ${w?.label || data.action}`
  if (data.plugin_namespace === 'http_monitor' && w) return `📡 ${w.label} (a cada ${w.interval}s)`
  if (w) return `Widget: ${w.label || w.type || 'desconhecido'}`
  return `Ação: ${data.plugin_namespace}.${data.action}`
}

export function useChatService(onWidgetsUpdated: (widgets: any[]) => void) {
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([])
  const [promptInput, setPromptInput] = useState('')
  const [isGenerating, setIsGenerating] = useState(false)
  const [pendingActions, setPendingActions] = useState<PendingWidget[]>([])
  const chatEndRef = useRef<HTMLDivElement>(null)
  const onWidgetsUpdatedRef = useRef(onWidgetsUpdated)
  onWidgetsUpdatedRef.current = onWidgetsUpdated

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

      if (data.text_response) {
        setChatHistory(prev => [...prev, { role: 'model', content: data.text_response }])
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
          operation: data.operation,
        }, ...prev])
      }
    } catch (e: any) {
      setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ Erro de conexão: ${e.message}`, isError: true }])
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
