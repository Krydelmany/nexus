import { useEffect, useRef, useState } from 'react'
import type { ChatMessage, OperationLogEntry, PendingWidget, WidgetData } from '../types/desktop'
import type { ConfigUpdatePayload, Widget } from 'shared-types'

import { SERVER_URL } from '../config'
const CHAT_HISTORY_LIMIT = 20

// --- Persistência de sessão ---
const STORAGE_KEY = 'nexus_session_v1'
const MAX_STORED_MESSAGES = 25
const MAX_STORED_OPERATIONS = 15

type StoredSession = {
  v: 1
  savedAt: string
  messages: ChatMessage[]
  operationLog: OperationLogEntry[]
}

function saveSession(messages: ChatMessage[], operationLog: OperationLogEntry[]) {
  try {
    const storable = messages
      .filter(m => !m.isError && !m.pendingId && m.type !== 'widget')
      .slice(-MAX_STORED_MESSAGES)
    const session: StoredSession = {
      v: 1,
      savedAt: new Date().toISOString(),
      messages: storable,
      operationLog: operationLog.slice(-MAX_STORED_OPERATIONS),
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session))
  } catch {}
}

function loadSession(): StoredSession | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as StoredSession
    if (parsed.v !== 1) return null
    return parsed
  } catch { return null }
}

function clearSession() {
  try { localStorage.removeItem(STORAGE_KEY) } catch {}
}

function formatTimeAgo(isoString: string): string {
  const diff = Date.now() - new Date(isoString).getTime()
  const h = Math.floor(diff / 3600000)
  const m = Math.floor((diff % 3600000) / 60000)
  if (h > 23) return `${Math.floor(h / 24)}d atrás`
  if (h > 0) return `${h}h atrás`
  if (m > 0) return `${m}min atrás`
  return 'agora'
}

function buildRestoredHistory(session: StoredSession): ChatMessage[] {
  const { messages, operationLog, savedAt } = session
  const result: ChatMessage[] = []

  if (operationLog.length > 0) {
    const lines = operationLog.slice(-8).map(o => `• ${o.summary}`).join('\n')
    result.push({
      role: 'model',
      content: `Sessão anterior (${formatTimeAgo(savedAt)}):\n${lines}`,
      type: 'system',
      sessionBoundary: true,
    })
  }

  messages.forEach((m, i) => {
    result.push(operationLog.length === 0 && i === 0 ? { ...m, sessionBoundary: true } : m)
  })

  return result
}

// --- Helpers de mensagem ---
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
  operation?: 'add_widget' | 'update_widget' | 'remove_widget' | 'reorder_widget'
  operation_summary?: string
  auto_approve?: boolean
}

function buildWidgetAutoMsg(data: ChatResponseData, allWidgets: Widget[]): string {
  if (data.generated_widgets) {
    return `${allWidgets.length} widgets de mídia gerados (Volume, Play/Pause, Anterior, Próxima)`
  }
  const w = allWidgets[0]
  if (w.type === 'timer') return `Timer criado: ${w.label} (${w.duration}s, modo ${w.mode})`
  if (w.type === 'text' && data.plugin_namespace === 'system_stats') return 'Monitor de sistema gerado.'
  if (w.type === 'slider') return `Controle gerado: ${w.label}`
  if (w.type === 'stat') {
    const statWidget = w as Widget & { _source_plugin?: string; interval?: number }
    if (data.plugin_namespace === 'weather' || statWidget._source_plugin === 'weather') {
      return `Widget de clima criado: ${w.label}`
    }
    return `Monitor HTTP criado: ${w.label} (atualiza a cada ${statWidget.interval}s)`
  }
  return `Widget gerado: ${w.label || w.type}`
}

function buildActionSummary(data: ChatResponseData, allWidgets: Widget[] | null): string {
  if (data.operation && data.operation_summary) {
    const icon = OP_ICONS[data.operation] || '•'
    return `${icon} ${data.operation_summary}`
  }
  if (data.generated_widgets) {
    return `Painel de Mídia Completo (${allWidgets!.length} widgets)`
  }
  const w = allWidgets?.[0]
  if (data.plugin_namespace === 'timer' && w && w.type === 'timer') {
    return `Timer de ${w.duration || 0}s - modo ${w.mode || 'countdown'}`
  }
  if (data.plugin_namespace === 'system_stats') return 'Monitor de Performance (CPU/RAM)'
  if (data.plugin_namespace === 'media') return `Controle de Mídia - ${w?.label || data.action}`
  if (data.plugin_namespace === 'http_monitor' && w && w.type === 'stat') {
    return `${w.label} (a cada ${w.interval}s)`
  }
  if (data.plugin_namespace === 'ai_dynamic') {
    return `Widget dinâmico: ${w?.label ?? 'Personalizado'}`
  }
  if (w) return `Widget: ${w.label || w.type || 'desconhecido'}`
  return `Ação: ${data.plugin_namespace}.${data.action}`
}

export function useChatService(onWidgetsUpdated: (widgets: WidgetData[]) => void) {
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>(() => {
    const session = loadSession()
    return session ? buildRestoredHistory(session) : []
  })
  const [operationLog, setOperationLog] = useState<OperationLogEntry[]>(() => {
    return loadSession()?.operationLog ?? []
  })
  const [promptInput, setPromptInput] = useState('')
  const [isGenerating, setIsGenerating] = useState(false)
  const [pendingActions, setPendingActions] = useState<PendingWidget[]>([])
  const [thinkingStep, setThinkingStep] = useState<string | null>(null)
  const [streamingContent, setStreamingContent] = useState<string | null>(null)
  const chatEndRef = useRef<HTMLDivElement>(null)
  const onWidgetsUpdatedRef = useRef(onWidgetsUpdated)
  const operationLogRef = useRef(operationLog)
  const abortControllerRef = useRef<AbortController | null>(null)

  useEffect(() => {
    onWidgetsUpdatedRef.current = onWidgetsUpdated
  }, [onWidgetsUpdated])

  useEffect(() => {
    operationLogRef.current = operationLog
  }, [operationLog])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chatHistory.length])

  // Persiste a sessão sempre que histórico ou log mudam
  useEffect(() => {
    saveSession(chatHistory, operationLog)
  }, [chatHistory, operationLog])

  const addOperation = (entry: OperationLogEntry) => {
    setOperationLog(prev => [...prev.slice(-(MAX_STORED_OPERATIONS - 1)), entry])
  }

  // Processa o payload completo do evento 'complete'
  // textAlreadyShown=true quando o texto foi exibido via streaming — evita mensagem duplicada
  const processCompletePayload = async (data: ChatResponseData, textAlreadyShown = false) => {
    if (data.error) {
      setChatHistory(prev => [...prev, { role: 'model', content: data.error!, isError: true, variant: 'error' as const }])
      return
    }

    const allWidgets = data.generated_widgets || (data.generated_widget ? [data.generated_widget] : null)
    const computedLayout = data.resulting_layout || (allWidgets ? {
      version: '1.0',
      layout: { columns: 2, widgets: allWidgets }
    } : null)

    if (!computedLayout) {
      if (data.text_response && !textAlreadyShown) {
        setChatHistory(prev => [...prev, { role: 'model', content: data.text_response! }])
      }
      return
    }

    const summary = buildActionSummary(data, allWidgets)

    if (data.auto_approve) {
      if (data.text_response) {
        setChatHistory(prev => [...prev, { role: 'model', content: data.text_response! }])
      } else if (allWidgets && allWidgets.length > 0) {
        setChatHistory(prev => [...prev, { role: 'model', content: buildWidgetAutoMsg(data, allWidgets) }])
      }
      try {
        const updateRes = await fetch(`${SERVER_URL}/api/update_config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(computedLayout)
        })
        if (updateRes.ok) {
          onWidgetsUpdatedRef.current(computedLayout.layout.widgets)
          if (!data.text_response && data.operation_summary && data.operation !== 'add_widget') {
            setChatHistory(prev => [...prev, { role: 'model', content: data.operation_summary!, variant: 'success' as const }])
          }
          addOperation({
            operation: data.operation ?? 'add_widget',
            summary,
            timestamp: new Date().toISOString(),
          })
        }
      } catch (e) {
        console.error('Auto-approve failed', e)
      }
    } else {
      type DynWidget = Widget & {
        _dynamic_code?: string
        _dynamic_html?: string
        _dynamic_description?: string
        _ast_analysis?: { ast_precheck: boolean; restricted_python: boolean }
      }
      const dynWidget = data.plugin_namespace === 'ai_dynamic'
        ? (allWidgets?.[0] as DynWidget | undefined)
        : undefined

      const actionId = String(Date.now())

      setChatHistory(prev => [...prev, {
        role: 'model',
        content: data.text_response || (allWidgets && allWidgets.length > 0 ? buildWidgetAutoMsg(data, allWidgets) : summary),
        type: 'widget' as const,
        widgetName: summary,
        pendingId: actionId,
      }])

      setPendingActions(prev => [{
        id: actionId,
        actionName: summary,
        layoutUpdate: computedLayout,
        timestamp: new Date().toISOString(),
        operation: data.operation as PendingWidget['operation'],
        ...(dynWidget && {
          isDynamic: true,
          dynamicCode: dynWidget._dynamic_code,
          dynamicHtml: dynWidget._dynamic_html,
          dynamicDescription: dynWidget._dynamic_description,
          astAnalysis: dynWidget._ast_analysis,
        }),
      }, ...prev])
    }
  }

  const handleSend = async () => {
    if (!promptInput.trim() || isGenerating || pendingActions.length > 0) return
    const userMsg = promptInput.trim()
    setPromptInput('')

    const updatedHistory = [...chatHistory, { role: 'user' as const, content: userMsg }]
    setChatHistory(updatedHistory)
    setIsGenerating(true)
    setThinkingStep('Analisando...')
    setStreamingContent(null)

    const abortController = new AbortController()
    abortControllerRef.current = abortController

    try {
      const cleanHistory = updatedHistory
        .filter(msg => !msg.isError && msg.type !== 'system')
        .slice(-CHAT_HISTORY_LIMIT)

      const res = await fetch(`${SERVER_URL}/api/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ history: cleanHistory.map(({ role, content }) => ({ role, content })) }),
        signal: abortController.signal,
      })

      if (!res.ok || !res.body) {
        setChatHistory(prev => [...prev, { role: 'model', content: 'Falha na comunicação com o servidor.', isError: true, variant: 'error' as const }])
        return
      }

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let liveText = ''
      let completeResult: ChatResponseData | null = null
      let hasError = false

      loop: while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const parts = buffer.split('\n\n')
        buffer = parts.pop() ?? ''

        for (const part of parts) {
          if (!part.startsWith('data: ')) continue
          try {
            const event = JSON.parse(part.slice(6))

            if (event.type === 'thinking') {
              setThinkingStep(event.content)
            } else if (event.type === 'text') {
              liveText += event.content
              setStreamingContent(liveText)
            } else if (event.type === 'tool_call') {
              const labels: Record<string, string> = {
                timer: 'Timer', system_stats: 'Sistema', media: 'Mídia',
                http_monitor: 'HTTP Monitor', weather: 'Clima', ai_dynamic: 'Widget IA',
                layout: 'Layout',
              }
              setThinkingStep(`${labels[event.plugin] ?? event.plugin} · ${event.action}`)
              setStreamingContent(null)
              liveText = ''
            } else if (event.type === 'complete') {
              completeResult = event.result
            } else if (event.type === 'error') {
              setChatHistory(prev => [...prev, { role: 'model', content: event.content, isError: true, variant: 'error' as const }])
              hasError = true
              break loop
            }
          } catch (e) {
            console.warn('Falha ao parsear evento SSE', e)
          }
        }
      }

      // Commit do texto acumulado — após o loop para evitar conflito de re-renders
      setStreamingContent(null)
      if (liveText && !hasError) {
        setChatHistory(prev => [...prev, { role: 'model', content: liveText }])
      }
      if (completeResult && !hasError) {
        await processCompletePayload(completeResult, !!liveText)
      }

    } catch (e: unknown) {
      if (e instanceof Error && e.name === 'AbortError') {
        setChatHistory(prev => [...prev, { role: 'model', content: 'Geração cancelada.', variant: 'muted' as const }])
      } else {
        const errorMsg = e instanceof Error ? e.message : 'Erro desconhecido'
        setChatHistory(prev => [...prev, { role: 'model', content: `Erro de conexão: ${errorMsg}`, isError: true, variant: 'error' as const }])
      }
    } finally {
      abortControllerRef.current = null
      setIsGenerating(false)
      setThinkingStep(null)
      setStreamingContent(null)
    }
  }

  const handleStop = () => {
    abortControllerRef.current?.abort()
  }

  const removePendingAction = (id: string) => {
    setPendingActions(prev => prev.filter(a => a.id !== id))
  }

  const addMessage = (msg: ChatMessage) => {
    setChatHistory(prev => [...prev, msg])
  }

  const clearChatHistory = () => {
    setChatHistory([])
    setOperationLog([])
    clearSession()
  }

  return {
    chatHistory,
    promptInput,
    setPromptInput,
    isGenerating,
    pendingActions,
    thinkingStep,
    streamingContent,
    chatEndRef,
    handleSend,
    handleStop,
    clearChatHistory,
    removePendingAction,
    addMessage,
    addOperation,
  }
}
