import { useEffect, useRef, useState } from 'react'
import type { ChatMessage, OperationLogEntry, PendingWidget, WidgetData } from '../types/desktop'
import type { ConfigUpdatePayload, Widget } from 'shared-types'

import { SERVER_URL } from '../config'
import { widgetRect } from '../utils/gridPreview'
import { keepCompletedTurns, prepareStoredMessages } from '../utils/chatSession'
import { buildWidgetFeedback, buildWidgetUpdateFeedback, settlePendingFeedback } from '../utils/widgetFeedback'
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
    const storable = prepareStoredMessages(messages, MAX_STORED_MESSAGES)
    const session: StoredSession = {
      v: 1,
      savedAt: new Date().toISOString(),
      messages: storable,
      operationLog: operationLog.slice(-MAX_STORED_OPERATIONS),
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session))
  } catch {
    // O chat continua funcional quando o navegador bloqueia o localStorage.
  }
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
  try {
    localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Limpar o histórico em memória ainda é suficiente sem acesso ao localStorage.
  }
}

function buildRestoredHistory(session: StoredSession): ChatMessage[] {
  const { operationLog, savedAt } = session
  const messages = keepCompletedTurns(session.messages)
  const result: ChatMessage[] = []

  // Um único bloco de abertura: a legenda "Conversa anterior · há X" e, se houve
  // mudanças no dispositivo, cada uma como item curto (o painel mostra em pílulas).
  if (operationLog.length > 0) {
    const recap = operationLog.slice(-8).map(o => o.summary)
    result.push({
      role: 'model',
      content: `Conversa anterior: ${recap.join('; ')}`,
      type: 'system',
      timestamp: savedAt,
      sessionBoundary: true,
      recap,
    })
  }

  messages.forEach((m, i) => {
    result.push(operationLog.length === 0 && i === 0 ? { ...m, sessionBoundary: true } : m)
  })

  return result
}

// --- Helpers de mensagem ---

interface ChatResponseData {
  error?: string
  text_response?: string
  pending_intent_id?: string
  warnings?: string[]  // avisos de sistema (voz separada da resposta do assistente)
  generated_widget?: Widget
  generated_widgets?: Widget[]
  resulting_layout?: ConfigUpdatePayload
  plugin_namespace?: string
  action?: string
  operation?: 'add_widget' | 'update_widget' | 'remove_widget' | 'reorder_widget'
  operation_summary?: string
  auto_approve?: boolean
  changed_widget_ids?: string[]
  proposal_id?: string
  // Resposta + registro do que o Nexus fez; é o que o modelo lê no próximo turno.
  history_entry?: string
  history_entry_approved?: string
  history_entry_rejected?: string
}

function buildActionSummary(data: ChatResponseData, allWidgets: Widget[] | null): string {
  if (data.operation && data.operation_summary) {
    return data.operation_summary
  }
  if (data.generated_widgets) {
    return `${allWidgets!.length} widgets adicionados`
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

export function useChatService(onWidgetsUpdated: (widgets: WidgetData[]) => void, deviceWidgets: WidgetData[]) {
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
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(null)
  const [pendingIntentId, setPendingIntentId] = useState<string | null>(null)
  const chatEndRef = useRef<HTMLDivElement>(null)
  const onWidgetsUpdatedRef = useRef(onWidgetsUpdated)
  const deviceWidgetsRef = useRef(deviceWidgets)
  const operationLogRef = useRef(operationLog)
  const abortControllerRef = useRef<AbortController | null>(null)

  useEffect(() => {
    onWidgetsUpdatedRef.current = onWidgetsUpdated
  }, [onWidgetsUpdated])

  useEffect(() => {
    deviceWidgetsRef.current = deviceWidgets
  }, [deviceWidgets])

  useEffect(() => {
    operationLogRef.current = operationLog
  }, [operationLog])

  const scrollToBottom = (behavior: 'smooth' | 'auto') => {
    if (chatEndRef.current) {
      const container = chatEndRef.current.closest('.nscroll') as HTMLElement | null;
      if (container) {
        container.scrollTo({ top: container.scrollHeight, behavior });
      } else if (chatEndRef.current.parentElement) {
        chatEndRef.current.parentElement.scrollTo({ top: chatEndRef.current.parentElement.scrollHeight, behavior });
      }
    }
  }

  useEffect(() => {
    scrollToBottom('smooth')
  }, [chatHistory.length])

  useEffect(() => {
    if (streamingContent || thinkingStep) {
      scrollToBottom('auto')
    }
  }, [streamingContent, thinkingStep])

  // Persiste a sessão sempre que histórico ou log mudam
  useEffect(() => {
    saveSession(chatHistory, operationLog)
  }, [chatHistory, operationLog])

  const addOperation = (entry: OperationLogEntry) => {
    setOperationLog(prev => [...prev.slice(-(MAX_STORED_OPERATIONS - 1)), entry])
  }

  const pushUniqueModelMsg = (content: string, extra?: Partial<ChatMessage>) => {
    setChatHistory(prev => {
      const last = prev[prev.length - 1]
      if (last && last.role === 'model' && last.content.trim() === content.trim()) {
        if (extra && extra.type === 'widget' && last.type !== 'widget') {
          const newPrev = [...prev]
          newPrev[newPrev.length - 1] = { ...last, ...extra }
          return newPrev
        }
        return prev
      }
      return [...prev, { role: 'model', content, timestamp: new Date().toISOString(), ...extra }]
    })
  }

  // Avisos operacionais chegam separados da voz do assistente. Eles permanecem no
  // histórico visual/persistido, mas não voltam ao modelo como se fossem uma resposta
  // dele — isso evitava recomendações e limitações antigas contaminarem o próximo turno.
  const pushWarnings = (data: ChatResponseData) => {
    const warnings = data.warnings ?? []
    if (warnings.length === 0) return
    setChatHistory(prev => [
      ...prev,
      ...warnings.map(w => ({
        role: 'model' as const,
        content: w,
        variant: 'warning' as const,
        includeInModel: false,
        timestamp: new Date().toISOString(),
      })),
    ])
  }

  // Processa o payload completo do evento 'complete'. `text_response` é a resposta
  // final, escrita depois que o modelo viu o resultado das ações; o texto que veio
  // em streaming é só a prévia (pode ser de uma rodada que depois foi corrigida).
  const processCompletePayload = async (data: ChatResponseData, liveText = '', streamMessageId?: string) => {
    if (data.error) {
      const match = data.error.match(/Posi[çc][ãa]o\s*\((\d+),\s*(\d+)\)\s*j[áa]\s*est[áa]\s*ocupada/i)
      let gridPreview = undefined
      if (match) {
        gridPreview = {
          columns: 2,
          widgets: deviceWidgetsRef.current,
          highlightRed: [{ x: parseInt(match[1], 10), y: parseInt(match[2], 10), w: 1, h: 1 }]
        }
      }
      pushUniqueModelMsg(data.error, { isError: true, variant: 'error' as const, gridPreview })
      return
    }

    const allWidgets = data.generated_widgets || (data.generated_widget ? [data.generated_widget] : null)
    const computedLayout = data.resulting_layout || (allWidgets ? {
      version: '1.0',
      layout: { columns: 2, widgets: allWidgets }
    } : null)

    const finalText = (data.text_response || '').trim() || liveText
    const modelContent = data.history_entry || undefined

    if (!computedLayout) {
      if (finalText) {
        pushUniqueModelMsg(finalText, { ...(streamMessageId ? { id: streamMessageId } : {}), modelContent })
      }
      pushWarnings(data)
      return
    }

    const summary = buildActionSummary(data, allWidgets)
    
    const oldWidgets = deviceWidgetsRef.current
    const newWidgets = computedLayout.layout.widgets

    // Destaque verde: widgets recém-criados (allWidgets) + widgets existentes movidos/
    // redimensionados/trocados/com skin aplicado (changed_widget_ids, vindo do backend) —
    // deduplicado por id, já que ambas as fontes podem coincidir num turno composto.
    const highlightSeen = new Set<string>()
    const highlightGreen: ReturnType<typeof widgetRect>[] = []
    for (const w of allWidgets ?? []) {
      if (w.id) {
        if (highlightSeen.has(w.id)) continue
        highlightSeen.add(w.id)
      }
      highlightGreen.push(widgetRect(w))
    }
    for (const id of data.changed_widget_ids ?? []) {
      if (highlightSeen.has(id)) continue
      const w = newWidgets.find(nw => nw.id === id)
      if (!w) continue
      highlightSeen.add(id)
      highlightGreen.push(widgetRect(w))
    }

    const removedWidgets = oldWidgets.filter(old => !newWidgets.find(nw => nw.id === old.id))
    const highlightRed = removedWidgets.map(widgetRect)
    const gridPreview = {
      columns: computedLayout.layout.columns,
      widgets: newWidgets,
      highlightGreen,
      highlightRed
    }

    if (data.auto_approve) {
      try {
        const updateRes = await fetch(`${SERVER_URL}/api/update_config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(computedLayout)
        })
        if (updateRes.status === 409) {
          throw new Error('o painel mudou enquanto a proposta era preparada; faça o pedido novamente')
        }
        if (!updateRes.ok) throw new Error(`servidor respondeu ${updateRes.status}`)

        onWidgetsUpdatedRef.current(computedLayout.layout.widgets)
        const feedback = finalText || (allWidgets && allWidgets.length > 0
          ? buildWidgetFeedback(allWidgets)
          : buildWidgetUpdateFeedback(newWidgets, data.changed_widget_ids, data.operation_summary || summary, 'updated', data.operation))
        pushUniqueModelMsg(feedback, { type: 'widget', widgetName: summary, gridPreview, modelContent })
        addOperation({
          operation: data.operation ?? 'add_widget',
          summary,
          timestamp: new Date().toISOString(),
        })
      } catch (error) {
        const reason = error instanceof Error ? error.message : 'erro desconhecido'
        pushUniqueModelMsg(
          `Não consegui aplicar “${summary}”: ${reason}. A alteração não foi marcada como concluída.`,
          { isError: true, variant: 'error' as const },
        )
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

      // Propostas manuais são autoritativas no backend. O ID não é um detalhe
      // visual local: ele liga o clique humano à proposta e ao layout guardado.
      const actionId = data.proposal_id
      if (!actionId) {
        pushUniqueModelMsg(
          'Não consegui preparar essa proposta para revisão. Gere a alteração novamente.',
          { isError: true, variant: 'error' as const },
        )
        pushWarnings(data)
        return
      }

      const feedback = allWidgets && allWidgets.length > 0
        ? buildWidgetFeedback(allWidgets, 'pending')
        : buildWidgetUpdateFeedback(newWidgets, data.changed_widget_ids, data.operation_summary || summary, 'pending', data.operation)
      const successMessage = allWidgets && allWidgets.length > 0
        ? buildWidgetFeedback(allWidgets)
        : buildWidgetUpdateFeedback(newWidgets, data.changed_widget_ids, data.operation_summary || summary, 'updated', data.operation)

      pushUniqueModelMsg(
        feedback,
        {
          type: 'widget' as const,
          widgetName: summary,
          pendingId: actionId,
          layoutUpdate: computedLayout,
          operation: data.operation,
          gridPreview,
        }
      )

      setPendingActions(prev => [{
        id: actionId,
        actionName: summary,
        successMessage,
        layoutUpdate: computedLayout,
        timestamp: new Date().toISOString(),
        operation: data.operation as PendingWidget['operation'],
        historyEntryApproved: data.history_entry_approved,
        historyEntryRejected: data.history_entry_rejected,
        ...(dynWidget && {
          isDynamic: true,
          dynamicCode: dynWidget._dynamic_code,
          dynamicHtml: dynWidget._dynamic_html,
          dynamicDescription: dynWidget._dynamic_description,
          astAnalysis: dynWidget._ast_analysis,
        }),
      }, ...prev])
    }

    pushWarnings(data)
  }

  // textOverride: envia um prompt direto (ex: dropdown da tela vazia), sem passar pelo input
  const handleSend = async (textOverride?: string) => {
    const userMsg = (textOverride ?? promptInput).trim()
    if (!userMsg || isGenerating || pendingActions.length > 0) return
    const intentIdForRequest = pendingIntentId
    setPromptInput('')

    const userMessage: ChatMessage = {
      role: 'user',
      content: userMsg,
      timestamp: new Date().toISOString(),
    }
    const updatedHistory = [...chatHistory, userMessage]
    setChatHistory(updatedHistory)
    setIsGenerating(true)
    setThinkingStep('Analisando...')
    setStreamingContent(null)
    const streamMessageId = `stream-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    setStreamingMessageId(streamMessageId)

    const abortController = new AbortController()
    abortControllerRef.current = abortController

    try {
      const cleanHistory = [
        ...keepCompletedTurns(chatHistory.filter(message => message.includeInModel !== false)),
        userMessage,
      ]
        .slice(-CHAT_HISTORY_LIMIT)

      const res = await fetch(`${SERVER_URL}/api/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          history: cleanHistory.map(({ role, content, modelContent }) => ({ role, content: modelContent ?? content })),
          ...(intentIdForRequest ? { pending_intent_id: intentIdForRequest } : {}),
        }),
        signal: abortController.signal,
      })

      if (!res.ok || !res.body) {
        setChatHistory(prev => [...prev, {
          role: 'model',
          content: 'Falha na comunicação com o servidor.',
          isError: true,
          variant: 'error' as const,
          timestamp: new Date().toISOString(),
        }])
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
              // O backend envia um label humano ("Montando o deck...") — o fallback
              // técnico plugin·action fica só para eventos antigos sem label.
              const labels: Record<string, string> = {
                timer: 'Timer', system_stats: 'Sistema', media: 'Mídia',
                http_monitor: 'HTTP Monitor', weather: 'Clima', ai_dynamic: 'Widget IA',
                layout: 'Layout',
              }
              setThinkingStep(event.label ?? `${labels[event.plugin] ?? event.plugin} · ${event.action}`)
              setStreamingContent(null)
              liveText = ''
            } else if (event.type === 'complete') {
              completeResult = event.result
              break loop
            } else if (event.type === 'error') {
              setChatHistory(prev => [...prev, {
                role: 'model',
                content: event.content,
                isError: true,
                variant: 'error' as const,
                timestamp: new Date().toISOString(),
              }])
              hasError = true
              break loop
            }
          } catch (e) {
            console.warn('Falha ao parsear evento SSE', e)
          }
        }
      }

      if (!completeResult && !hasError) {
        pushUniqueModelMsg(
          'A resposta do servidor foi interrompida antes de ser concluída. Tente novamente.',
          { isError: true, variant: 'error' as const },
        )
        hasError = true
      }

      // Commit do texto acumulado — após o loop para evitar conflito de re-renders
      setStreamingContent(null)
      if (liveText && !hasError && !completeResult) {
        setChatHistory(prev => [...prev, {
          id: streamMessageId,
          role: 'model',
          content: liveText,
          timestamp: new Date().toISOString(),
        }])
      }
      if (completeResult && !hasError) {
        // O token enviado continua disponível durante falhas/abort. Somente o
        // terminal `complete` confirma que ele foi consumido; uma nova pergunta
        // pode substituí-lo por outro id opaco.
        if (completeResult.pending_intent_id) {
          setPendingIntentId(completeResult.pending_intent_id)
        } else if (!completeResult.error) {
          setPendingIntentId(null)
        }
        await processCompletePayload(completeResult, liveText, streamMessageId)
      }

    } catch (e: unknown) {
      if (e instanceof Error && e.name === 'AbortError') {
        setChatHistory(prev => [...prev, {
          role: 'model',
          content: 'Geração cancelada.',
          variant: 'muted' as const,
          timestamp: new Date().toISOString(),
        }])
      } else {
        const errorMsg = e instanceof Error ? e.message : 'Erro desconhecido'
        setChatHistory(prev => [...prev, {
          role: 'model',
          content: `Erro de conexão: ${errorMsg}`,
          isError: true,
          variant: 'error' as const,
          timestamp: new Date().toISOString(),
        }])
      }
    } finally {
      abortControllerRef.current = null
      setIsGenerating(false)
      setThinkingStep(null)
      setStreamingContent(null)
      setStreamingMessageId(null)
    }
  }

  const handleStop = () => {
    abortControllerRef.current?.abort()
  }

  const settlePendingAction = (
    id: string,
    outcome:
      | { status: 'approved'; message: string; modelContent?: string }
      | { status: 'rejected'; actionName: string; modelContent?: string }
      | { status: 'discarded'; message: string },
  ) => {
    setPendingActions(prev => prev.filter(a => a.id !== id))
    setChatHistory(prev => settlePendingFeedback(prev, id, outcome))
  }

  const addMessage = (msg: ChatMessage) => {
    setChatHistory(prev => [...prev, { timestamp: new Date().toISOString(), ...msg }])
  }

  const clearChatHistory = () => {
    setChatHistory([])
    setOperationLog([])
    setPendingIntentId(null)
    clearSession()
  }

  const clearOperationLog = () => {
    setOperationLog([])
  }

  return {
    chatHistory,
    promptInput,
    setPromptInput,
    isGenerating,
    pendingActions,
    thinkingStep,
    streamingContent,
    streamingMessageId,
    chatEndRef,
    handleSend,
    handleStop,
    clearChatHistory,
    clearOperationLog,
    settlePendingAction,
    addMessage,
    addOperation,
    operationLog,
  }
}
