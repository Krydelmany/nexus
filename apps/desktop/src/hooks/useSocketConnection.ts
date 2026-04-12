import { useEffect, useRef, useState } from 'react'
import { io, type Socket } from 'socket.io-client'
import type { WidgetData } from '../types/desktop'
import type { ConfigUpdatePayload } from 'shared-types'

import { SERVER_URL } from '../config'

export function useSocketConnection(onLayoutUpdate: (update: { widgets: WidgetData[], columns: number }) => void) {
  const [connected, setConnected] = useState(false)
  const onLayoutUpdateRef = useRef(onLayoutUpdate)

  useEffect(() => {
    onLayoutUpdateRef.current = onLayoutUpdate
  }, [onLayoutUpdate])

  useEffect(() => {
    const s: Socket = io(SERVER_URL, {
      reconnection: true,
      reconnectionAttempts: Infinity,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 10000,
    })

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'desktop' })
    })

    s.on('disconnect', () => setConnected(false))

    s.on('config_update', (data: ConfigUpdatePayload) => {
      if (data?.layout?.widgets) {
        onLayoutUpdateRef.current({
          widgets: data.layout.widgets as WidgetData[],
          columns: data.layout.columns ?? 2,
        })
      }
    })

    return () => { s.disconnect() }
  }, [])

  return { connected }
}
