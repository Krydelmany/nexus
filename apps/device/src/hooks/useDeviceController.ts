import { useEffect, useRef, useState } from 'react'
import { io, Socket } from 'socket.io-client'
import type { DeviceLayout, ActionPayload, ConfigUpdatePayload } from 'shared-types'

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://localhost:8000'
// Token compartilhado com o backend (igual ao NEXUS_API_TOKEN). Vazio = sem auth.
const NEXUS_TOKEN = (import.meta.env.VITE_NEXUS_TOKEN ?? '').trim()

export function useDeviceController() {
  const [layout, setLayout] = useState<DeviceLayout | null>(null)
  const socketRef = useRef<Socket | null>(null)
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    const s = io(BACKEND_URL, {
      reconnection: true,
      reconnectionAttempts: Infinity,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 10000,
      auth: { token: NEXUS_TOKEN },
    })
    socketRef.current = s

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'device' })
    })

    s.on('config_update', (payload: ConfigUpdatePayload) => {
      if (payload && payload.layout) {
        setLayout(payload.layout)
      }
    })

    s.on('disconnect', () => setConnected(false))

    return () => { s.disconnect() }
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
    handleAction,
    updateWidgetConfig,
  }
}