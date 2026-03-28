import { useEffect, useRef, useState } from 'react'
import { io, Socket } from 'socket.io-client'
import type { DeviceLayout, ActionPayload, ConfigUpdatePayload, Widget } from 'shared-types'

export function useDeviceController() {
  const [layout, setLayout] = useState<DeviceLayout | null>(null)
  const socketRef = useRef<Socket | null>(null)
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    const s = io(import.meta.env.VITE_BACKEND_URL ?? 'http://localhost:8000')
    socketRef.current = s

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'device' })
    })

    s.on('config_update', (payload: ConfigUpdatePayload) => {
      const media = payload?.layout?.widgets?.find((w: Widget) => w.type === 'media_player')
      if (media && media.type === 'media_player') {
        console.log('[config_update] Media widget:', {
          title: media.title,
          artist: media.artist,
          position: media.position_s,
          duration: media.duration_s,
          hasThumb: !!media.thumbnail_b64
        })
      }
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
      console.log('Emitting button_press:', action)
      socket.emit('button_press', action)
    }
  }

  return {
    layout,
    connected,
    handleAction,
  }
}