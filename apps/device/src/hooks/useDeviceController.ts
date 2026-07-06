import { useEffect, useRef, useState } from 'react'
import { io, Socket } from 'socket.io-client'
import type { DeviceLayout, ActionPayload, ConfigUpdatePayload } from 'shared-types'

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://localhost:8000'
// Token compartilhado com o backend (igual ao NEXUS_API_TOKEN). Vazio = sem auth.
const NEXUS_TOKEN = (import.meta.env.VITE_NEXUS_TOKEN ?? '').trim()

export type ActionFeedback = {
  command: string
  status: 'success' | 'error'
  message: string
  // Timestamp local — diferencia dois feedbacks iguais em sequência (key do toast)
  ts: number
}

export function useDeviceController() {
  const [layout, setLayout] = useState<DeviceLayout | null>(null)
  const socketRef = useRef<Socket | null>(null)
  const [connected, setConnected] = useState(false)
  const [feedback, setFeedback] = useState<ActionFeedback | null>(null)
  const feedbackTimerRef = useRef<number>(0)
  // Skeleton de widget em criação — quick action com I/O lento (ex: weather leva
  // segundos entre geocoding e API); sem isto o device fica "mudo" até o widget chegar.
  const [pendingWidget, setPendingWidget] = useState<{ namespace: string } | null>(null)
  const pendingTimerRef = useRef<number>(0)

  useEffect(() => {
    const s = io(BACKEND_URL, {
      reconnection: true,
      reconnectionAttempts: Infinity,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 10000,
      auth: { token: NEXUS_TOKEN },
    })
    socketRef.current = s

    const clearPending = () => {
      clearTimeout(pendingTimerRef.current)
      setPendingWidget(null)
    }

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'device' })
    })

    s.on('config_update', (payload: ConfigUpdatePayload) => {
      if (payload && payload.layout) {
        setLayout(payload.layout)
        clearPending() // o widget real chegou (ou o layout mudou) — skeleton sai
      }
    })

    s.on('widget_pending', (data: { namespace: string }) => {
      if (!data?.namespace) return
      setPendingWidget({ namespace: data.namespace })
      // Cinto de segurança: se nenhum config_update/clear chegar (ex: servidor
      // caiu no meio), o skeleton não pode ficar pra sempre. 12s > timeout de 10s
      // do plugin no servidor.
      clearTimeout(pendingTimerRef.current)
      pendingTimerRef.current = window.setTimeout(() => setPendingWidget(null), 12000)
    })

    s.on('widget_pending_clear', clearPending)

    // Resultado de ações GLOBAIS (abrir app, webhook, macro, trocar perfil) —
    // toast transitório: sem isto, apertar o botão não mostra nada na tela.
    s.on('action_feedback', (data: { command: string; status: 'success' | 'error'; message: string }) => {
      if (!data?.message) return
      setFeedback({ ...data, ts: Date.now() })
      clearTimeout(feedbackTimerRef.current)
      feedbackTimerRef.current = window.setTimeout(() => setFeedback(null), 2600)
    })

    s.on('disconnect', () => setConnected(false))

    return () => {
      clearTimeout(feedbackTimerRef.current)
      clearTimeout(pendingTimerRef.current)
      s.disconnect()
    }
  }, [])

  const handleAction = (action: ActionPayload) => {
    const socket = socketRef.current
    if (socket && socket.connected) {
      socket.emit('button_press', action)
    }
  }

  const updateWidgetConfig = async (
    widgetId: string,
    config: Record<string, string | number | boolean>
  ) => {
    if (!layout) return
    const updatedWidgets = layout.widgets.map(w =>
      w.id === widgetId ? { ...w, _config: config } : w
    )
    const payload = {
      version: '1.0',
      layout: { columns: layout.columns, widgets: updatedWidgets },
    }
    try {
      await fetch(`${BACKEND_URL}/api/update_config`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(NEXUS_TOKEN ? { 'X-Nexus-Token': NEXUS_TOKEN } : {}),
        },
        body: JSON.stringify(payload),
      })
    } catch (e) {
      console.error('[device] Config update failed', e)
    }
  }

  return {
    layout,
    connected,
    feedback,
    pendingWidget,
    handleAction,
    updateWidgetConfig,
  }
}