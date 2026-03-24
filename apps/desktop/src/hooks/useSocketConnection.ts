import { useEffect, useRef, useState } from 'react'
import { io, type Socket } from 'socket.io-client'
import type { WidgetData } from '../types/desktop'

const SERVER_URL = 'http://localhost:8000'

export function useSocketConnection(onConfigUpdate: (widgets: WidgetData[]) => void) {
  const [connected, setConnected] = useState(false)
  const onConfigUpdateRef = useRef(onConfigUpdate)
  onConfigUpdateRef.current = onConfigUpdate

  useEffect(() => {
    const s: Socket = io(SERVER_URL)

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'desktop' })
    })

    s.on('disconnect', () => setConnected(false))

    s.on('config_update', (data: any) => {
      if (data?.layout?.widgets) {
        onConfigUpdateRef.current(data.layout.widgets)
      }
    })

    return () => { s.disconnect() }
  }, [])

  return { connected }
}
