import { useEffect, useRef, useState } from 'react'
import { io } from 'socket.io-client'
import type { ChatMessage, PendingWidget, QuickAction, WidgetData } from '../types/desktop'

export function useDesktopController() {
  const [connected, setConnected] = useState(false)
  const [promptInput, setPromptInput] = useState('')
  const [isGenerating, setIsGenerating] = useState(false)
  const [pendingActions, setPendingActions] = useState<PendingWidget[]>([])
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([])
  const [deviceWidgets, setDeviceWidgets] = useState<WidgetData[]>([])
  const [clearConfirm, setClearConfirm] = useState(false)

  const chatEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chatHistory, isGenerating])

  useEffect(() => {
    const s = io('http://localhost:8000')

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'desktop' })
    })

    s.on('disconnect', () => setConnected(false))

    s.on('config_update', (data: any) => {
      if (data?.layout?.widgets) {
        setDeviceWidgets(data.layout.widgets)
      }
    })

    return () => { s.disconnect() }
  }, [])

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
        .slice(-20)

      const res = await fetch('http://localhost:8000/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ history: cleanHistory.map(({ role, content }) => ({ role, content })) })
      })

      if (res.ok) {
        const data = await res.json()
        if (data.error) {
          setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ ${data.error}`, isError: true }])
        } else {
          if (data.text_response) {
            setChatHistory(prev => [...prev, { role: 'model', content: data.text_response }])
          }

          const allWidgets = data.generated_widgets || (data.generated_widget ? [data.generated_widget] : null)

          const computedLayout = data.resulting_layout || (allWidgets ? {
            version: '1.0',
            layout: { columns: 2, widgets: allWidgets }
          } : null)

          if (computedLayout) {
            if (allWidgets && allWidgets.length > 0 && !data.text_response) {
              let autoMsg: string
              if (data.generated_widgets) {
                autoMsg = `✅ ${allWidgets.length} widgets de mídia gerados (Volume, Play/Pause, Anterior, Próxima)`
              } else {
                const w = allWidgets[0]
                autoMsg = `✅ Widget gerado: ${w.label || w.type}`
                if (w.type === 'timer') autoMsg = `✅ Timer criado: ${w.label} (${w.duration}s, modo ${w.mode})`
                else if (w.type === 'text' && data.plugin_namespace === 'system_stats') autoMsg = `✅ Monitor de sistema gerado.`
                else if (w.type === 'slider') autoMsg = `✅ Controle gerado: ${w.label}`
                else if (w.type === 'stat' && (data.plugin_namespace === 'weather' || w._source_plugin === 'weather')) autoMsg = `✅ Widget de clima criado: ${w.label}`
                else if (w.type === 'stat') autoMsg = `✅ Monitor HTTP criado: ${w.label} (atualiza a cada ${w.interval}s)`
              }
              setChatHistory(prev => [...prev, { role: 'model', content: autoMsg }])
            }

            const opIcons: Record<string, string> = {
              add_widget: '+',
              update_widget: '✏',
              remove_widget: '✕',
              reorder_widget: '↕',
            }
            let summary: string
            if (data.operation && data.operation_summary) {
              const icon = opIcons[data.operation] || '•'
              summary = `${icon} ${data.operation_summary}`
            } else if (data.generated_widgets) {
              summary = `🎵 Painel de Mídia Completo (${allWidgets!.length} widgets)`
            } else {
              const w = allWidgets?.[0]
              summary = `Ação: ${data.plugin_namespace}.${data.action}`
              if (data.plugin_namespace === 'timer' && w) summary = `Timer de ${w.duration || 0}s - modo ${w.mode || 'countdown'}`
              else if (data.plugin_namespace === 'system_stats') summary = 'Monitor de Performance (CPU/RAM)'
              else if (data.plugin_namespace === 'media') summary = `Controle de Mídia - ${w?.label || data.action}`
              else if (data.plugin_namespace === 'http_monitor' && w) summary = `📡 ${w.label} (a cada ${w.interval}s)`
              else if (w) summary = `Widget: ${w.label || w.type || 'desconhecido'}`
            }

            if (data.auto_approve) {
              try {
                const res = await fetch('http://localhost:8000/api/update_config', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify(computedLayout)
                })
                if (res.ok) {
                  setDeviceWidgets(computedLayout.layout.widgets)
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
          }
        }
      } else {
        setChatHistory(prev => [...prev, { role: 'model', content: '⚠️ Falha na comunicação com o servidor.', isError: true }])
      }
    } catch (e: any) {
      setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ Erro de conexão: ${e.message}`, isError: true }])
    } finally {
      setIsGenerating(false)
    }
  }

  const handleQuickAction = async (qa: QuickAction) => {
    if (isGenerating) return
    setIsGenerating(true)
    try {
      const res = await fetch('http://localhost:8000/api/quick_action', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(qa)
      })
      const data = await res.json()
      if (data.status === 'duplicate') {
        setChatHistory(prev => [...prev, { role: 'model', content: `ℹ️ ${data.message}` }])
      } else if (data.status === 'error') {
        setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ ${data.message}`, isError: true }])
      } else {
        setDeviceWidgets(data.layout.widgets)
      }
    } catch (e: any) {
      setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ Erro: ${e.message}`, isError: true }])
    } finally {
      setIsGenerating(false)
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
      const res = await fetch('http://localhost:8000/api/update_config', {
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
    setPendingActions(prev => prev.filter(a => a.id !== id))

    if (approved && action) {
      try {
        const res = await fetch('http://localhost:8000/api/update_config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(action.layoutUpdate)
        })
        if (res.ok) {
          setDeviceWidgets(action.layoutUpdate.layout.widgets)
        }
      } catch (e) {
        console.error('Failed to push update', e)
      }
    }
  }

  const clearChatHistory = () => setChatHistory([])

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