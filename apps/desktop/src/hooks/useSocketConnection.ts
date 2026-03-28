import { useEffect, useRef, useState } from 'react'
import { io, type Socket } from 'socket.io-client'
import type { WidgetData } from '../types/desktop'
import type { ConfigUpdatePayload } from 'shared-types'

const SERVER_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://localhost:8000'

export function useSocketConnection(onConfigUpdate: (widgets: WidgetData[]) => void) {
  const [connected, setConnected] = useState(false)
  const onConfigUpdateRef = useRef(onConfigUpdate)

  useEffect(() => {
    onConfigUpdateRef.current = onConfigUpdate
  }, [onConfigUpdate])

  useEffect(() => {
    const s: Socket = io(SERVER_URL)

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'desktop' })
    })

    s.on('disconnect', () => setConnected(false))

    s.on('config_update', (data: ConfigUpdatePayload) => {
      if (data?.layout?.widgets) {
        onConfigUpdateRef.current(data.layout.widgets as WidgetData[])
      }
    })

    return () => { s.disconnect() }
  }, [])

  return { connected }
}
