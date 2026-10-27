import { useEffect, useRef, useState } from 'react'
import { io, type Socket } from 'socket.io-client'
import type { WidgetData, UserProfileSocketPayload } from '../types/desktop'
import type { ConfigUpdatePayload } from 'shared-types'

import { SERVER_URL, NEXUS_TOKEN } from '../config'
import { ACTION_PACKAGE_EVENT } from './actionPackageEvents'
import { ACTIVITY_EVENT } from './useActivityFeed'
import { DEVICE_SETTINGS_EVENT } from './useDeviceAppearance'

export function useSocketConnection(
  onLayoutUpdate: (update: { widgets: WidgetData[], columns: number }) => void,
  onProfileUpdate?: (payload: UserProfileSocketPayload) => void,
) {
  const [connected, setConnected] = useState(false)
  const [deviceConnected, setDeviceConnected] = useState(false)
  const onLayoutUpdateRef = useRef(onLayoutUpdate)
  const onProfileUpdateRef = useRef(onProfileUpdate)

  useEffect(() => {
    onLayoutUpdateRef.current = onLayoutUpdate
  }, [onLayoutUpdate])

  useEffect(() => {
    onProfileUpdateRef.current = onProfileUpdate
  }, [onProfileUpdate])

  useEffect(() => {
    const s: Socket = io(SERVER_URL, {
      reconnection: true,
      reconnectionAttempts: Infinity,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 10000,
      auth: { token: NEXUS_TOKEN },
    })

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'desktop' })
    })

    s.on('disconnect', () => {
      setConnected(false)
      setDeviceConnected(false)
    })

    s.on('device_presence', (data: { connected?: boolean }) => {
      setDeviceConnected(data?.connected === true)
    })

    s.on('config_update', (data: ConfigUpdatePayload) => {
      if (data?.layout?.widgets) {
        onLayoutUpdateRef.current({
          widgets: data.layout.widgets as WidgetData[],
          columns: data.layout.columns ?? 2,
        })
      }
    })

    // Estado interativo de HTML não é uma operação estrutural de layout, mas o
    // desktop precisa do snapshot para não sobrescrevê-lo numa edição posterior.
    s.on('html_widget_state_update', (data: ConfigUpdatePayload) => {
      if (data?.layout?.widgets) {
        onLayoutUpdateRef.current({
          widgets: data.layout.widgets as WidgetData[],
          columns: data.layout.columns ?? 2,
        })
      }
    })

    // Aparência escolhida para o device: as prévias (palco, painel) acompanham.
    s.on('device_settings', (data: unknown) => {
      window.dispatchEvent(new CustomEvent(DEVICE_SETTINGS_EVENT, { detail: data }))
    })

    // Diário de atividade: um evento novo do Core vai direto para a tela, se ela estiver aberta.
    s.on('activity_event', (data: unknown) => {
      window.dispatchEvent(new CustomEvent(ACTIVITY_EVENT, { detail: data }))
    })

    // Plugins do LED: a tela de Plugins mostra o LED como ele está agora.
    s.on('action_package_state', (data: unknown) => {
      window.dispatchEvent(new CustomEvent(ACTION_PACKAGE_EVENT, { detail: data }))
    })

    s.on('user_profile_changed', (data: UserProfileSocketPayload) => {
      if (data?.state) onProfileUpdateRef.current?.(data)
    })

    return () => { s.disconnect() }
  }, [])

  return { connected, deviceConnected }
}
