import { useCallback, useEffect, useRef, useState } from 'react'
import { io, Socket } from 'socket.io-client'
import type {
  ActionPackageSnapshot,
  DeviceLayout,
  ActionPayload,
  ConfigUpdatePayload,
  HtmlWidgetState,
  HtmlWidgetStateSavePayload,
} from 'shared-types'
import {
  htmlWidgetStatesEqual,
  mergePendingHtmlWidgetStates,
} from '../utils/htmlWidgetState'
import { BACKEND_URL } from '../utils/backendUrl'
import {
  IDLE_ACTIVITY,
  createActivityController,
  isDeviceActivityPayload,
  type ActivityView,
} from '../utils/activityController'
import { DEFAULT_DISPLAY, displayFromPayload, isDeviceSettingsPayload, type DeviceDisplay } from '../utils/deviceDisplay'
import { extractRenderAckPayload, scheduleRenderAck } from '../utils/layoutRenderAck'

// Token compartilhado com o backend (igual ao NEXUS_API_TOKEN). Vazio = sem auth.
const NEXUS_TOKEN = (import.meta.env.VITE_NEXUS_TOKEN ?? '').trim()

export type ActionFeedback = {
  command: string
  status: 'success' | 'error'
  message: string
  // Timestamp local — diferencia dois feedbacks iguais em sequência (key do toast)
  ts: number
}

// A régua do device mostra estes três estados — "offline" também cobre o boot,
// antes da primeira conexão; "reconnecting" só faz sentido depois de já ter
// conectado ao menos uma vez.
export type ConnectionState = 'connected' | 'reconnecting' | 'offline'

export type ActiveProfile = { id: string; name: string; first_name?: string } | null

type HtmlWidgetStateSaveResult = {
  status: 'ok' | 'error'
  message?: string
}

const HTML_STATE_DEBOUNCE_MS = 600

function authHeaders(): Record<string, string> {
  return NEXUS_TOKEN ? { 'X-Nexus-Token': NEXUS_TOKEN } : {}
}

export function useDeviceController() {
  const [layout, setLayout] = useState<DeviceLayout | null>(null)
  const socketRef = useRef<Socket | null>(null)
  const [connection, setConnection] = useState<ConnectionState>('offline')
  const [activeProfile, setActiveProfile] = useState<ActiveProfile>(null)
  const [feedback, setFeedback] = useState<ActionFeedback | null>(null)
  const feedbackTimerRef = useRef<number>(0)
  // Skeleton de widget em criação — quick action com I/O lento (ex: weather leva
  // segundos entre geocoding e API); sem isto o device fica "mudo" até o widget chegar.
  const [pendingWidget, setPendingWidget] = useState<{ namespace: string } | null>(null)
  const pendingTimerRef = useRef<number>(0)
  // Aura: o backend avisa quando o assistente está pensando ou uma skin está sendo aplicada.
  const [activity, setActivity] = useState<ActivityView>(IDLE_ACTIVITY)
  // Plugins de botão: snapshot do host por plugin_id (LED espelhado, tempo, falha).
  const [actionPackages, setActionPackages] = useState<Record<string, ActionPackageSnapshot>>({})
  // Modo claro/escuro e luz de atividade, escolhidos nas Configurações do desktop.
  const [display, setDisplay] = useState<DeviceDisplay>(DEFAULT_DISPLAY)
  const pendingHtmlStatesRef = useRef<Map<string, HtmlWidgetState>>(new Map())
  const htmlStateTimersRef = useRef<Map<string, number>>(new Map())

  const reportStateSaveError = useCallback((message: string) => {
    setFeedback({
      command: 'html_widget_state_save',
      status: 'error',
      message,
      ts: Date.now(),
    })
    clearTimeout(feedbackTimerRef.current)
    feedbackTimerRef.current = window.setTimeout(() => setFeedback(null), 2600)
  }, [])

  const emitHtmlWidgetState = useCallback((
    socket: Socket,
    widgetId: string,
    state: HtmlWidgetState,
  ) => {
    const payload: HtmlWidgetStateSavePayload = { widget_id: widgetId, state }
    socket.emit('html_widget_state_save', payload, (result: HtmlWidgetStateSaveResult) => {
      const latestState = pendingHtmlStatesRef.current.get(widgetId)
      if (result?.status === 'ok') {
        if (latestState && htmlWidgetStatesEqual(latestState, state)) {
          pendingHtmlStatesRef.current.delete(widgetId)
        }
        return
      }
      if (result?.status === 'error') {
        // Um erro de uma revisão antiga não deve alarmar o usuário se uma revisão
        // mais nova já estiver aguardando envio/confirmação.
        if (latestState && htmlWidgetStatesEqual(latestState, state)) {
          reportStateSaveError(result.message ?? 'Não foi possível salvar o estado do widget.')
        }
      }
    })
  }, [reportStateSaveError])

  const flushPendingHtmlStates = useCallback((socket: Socket) => {
    htmlStateTimersRef.current.forEach(timer => clearTimeout(timer))
    htmlStateTimersRef.current.clear()
    if (!socket.connected) return
    pendingHtmlStatesRef.current.forEach((state, widgetId) => {
      emitHtmlWidgetState(socket, widgetId, state)
    })
  }, [emitHtmlWidgetState])

  useEffect(() => {
    const s = io(BACKEND_URL, {
      reconnection: true,
      reconnectionAttempts: Infinity,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 10000,
      auth: { token: NEXUS_TOKEN },
    })
    socketRef.current = s
    const activityController = createActivityController({ onChange: setActivity })

    // "Offline" cobre o boot (antes da primeira conexão); "reconectando" só é
    // honesto depois de já ter conectado uma vez.
    let hasConnected = false

    const clearPending = () => {
      clearTimeout(pendingTimerRef.current)
      setPendingWidget(null)
    }

    const applyServerLayout = (serverLayout: DeviceLayout) => {
      const htmlWidgets = new Map(
        serverLayout.widgets
          .filter(widget => widget.type === 'html')
          .map(widget => [widget.id, widget] as const),
      )

      // Remove confirmações observadas no próprio snapshot e revisões de widgets
      // que já não existem. O restante ainda é local/não confirmado e prevalece
      // sobre snapshots que podem ter sido emitidos antes do ack correspondente.
      pendingHtmlStatesRef.current.forEach((state, widgetId) => {
        const serverWidget = htmlWidgets.get(widgetId)
        if (!serverWidget || htmlWidgetStatesEqual(serverWidget._state, state)) {
          pendingHtmlStatesRef.current.delete(widgetId)
        }
      })

      setLayout(mergePendingHtmlWidgetStates(serverLayout, pendingHtmlStatesRef.current))
    }

    const applyActionSnapshot = (snapshot: ActionPackageSnapshot) => {
      if (!snapshot?.plugin_id || typeof snapshot.event_seq !== 'number') return
      setActionPackages(previous => {
        const current = previous[snapshot.plugin_id]
        // Respostas HTTP e eventos podem chegar fora de ordem: nunca regredir.
        if (current && current.event_seq > snapshot.event_seq) return previous
        return { ...previous, [snapshot.plugin_id]: snapshot }
      })
    }

    s.on('action_package_state', applyActionSnapshot)

    s.on('connect', () => {
      hasConnected = true
      // Semeia o estado ao (re)conectar: eventos perdidos offline não voltam.
      fetch(`${BACKEND_URL}/api/actions`, { headers: authHeaders() })
        .then(response => response.ok ? response.json() : null)
        .then((body: { packages?: ActionPackageSnapshot[] } | null) => {
          body?.packages?.forEach(applyActionSnapshot)
        })
        .catch(() => {})
      setConnection('connected')
      // O ack garante que o backend já associou o papel "device" antes de aceitar
      // estados acumulados durante uma desconexão.
      s.emit('register', { type: 'device' }, () => flushPendingHtmlStates(s))
    })

    // O backend emite o perfil ativo ao registrar e a cada troca — o device
    // mostra de quem é o painel na régua (não depende do LLM).
    s.on('user_profile_changed', (payload: { active_profile?: { id?: unknown; name?: unknown; first_name?: unknown } | null }) => {
      const profile = payload?.active_profile
      const name = typeof profile?.name === 'string' ? profile.name : ''
      const firstName = typeof profile?.first_name === 'string' ? profile.first_name : ''
      setActiveProfile(name ? { id: String(profile?.id ?? ''), name, first_name: firstName } : null)
    })

    // Eventos do Manager (reconexão) vivem em s.io, não no socket.
    s.io.on('reconnect_attempt', () => setConnection('reconnecting'))
    s.on('connect_error', () => {
      if (!hasConnected) setConnection('offline')
    })

    const pendingRenderAckCancels = new Set<() => void>()

    s.on('config_update', (payload: ConfigUpdatePayload) => {
      if (payload && payload.layout) {
        applyServerLayout(payload.layout)
        clearPending() // o widget real chegou (ou o layout mudou) — skeleton sai
        const ackPayload = extractRenderAckPayload(payload)
        if (ackPayload) {
          let cancel: (() => void) | null = null
          cancel = scheduleRenderAck(ackPayload, ack => {
            if (cancel) pendingRenderAckCancels.delete(cancel)
            if (s.connected) {
              s.emit('layout_render_ack', ack)
            }
          })
          pendingRenderAckCancels.add(cancel)
        }
      }
    })

    s.on('html_widget_state_update', (payload: ConfigUpdatePayload) => {
      if (payload?.layout) applyServerLayout(payload.layout)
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

    s.on('device_settings', (payload: unknown) => {
      if (isDeviceSettingsPayload(payload)) setDisplay(displayFromPayload(payload))
    })

    s.on('device_activity', (payload: unknown) => {
      if (isDeviceActivityPayload(payload)) activityController.apply(payload)
    })

    // Resultado de ações GLOBAIS (abrir app, webhook, macro, trocar perfil) —
    // toast transitório: sem isto, apertar o botão não mostra nada na tela.
    s.on('action_feedback', (data: { command: string; status: 'success' | 'error'; message: string }) => {
      // Sucesso não precisa de aviso: o widget já mostra o que mudou. Só erro aparece.
      if (!data?.message || data.status !== 'error') return
      setFeedback({ ...data, ts: Date.now() })
      clearTimeout(feedbackTimerRef.current)
      feedbackTimerRef.current = window.setTimeout(() => setFeedback(null), 2600)
    })

    s.on('disconnect', () => {
      activityController.reset() // sem backend não há o que sinalizar
      setConnection(s.active && hasConnected ? 'reconnecting' : 'offline')
    })

    return () => {
      pendingRenderAckCancels.forEach(cancel => cancel())
      pendingRenderAckCancels.clear()
      activityController.dispose()
      clearTimeout(feedbackTimerRef.current)
      clearTimeout(pendingTimerRef.current)
      flushPendingHtmlStates(s)
      s.disconnect()
    }
  }, [flushPendingHtmlStates])

  const pressPluginAction = useCallback((
    pluginId: string,
    actionId: string,
    params: Record<string, number | boolean> = {},
  ) => {
    // O snapshot volta pelo evento 'action_package_state'; a resposta HTTP só
    // importa quando o host recusa antes de rodar o plugin (o evento também chega).
    fetch(`${BACKEND_URL}/api/actions/${encodeURIComponent(pluginId)}/press/${encodeURIComponent(actionId)}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({ params }),
    }).catch(error => console.error('[device] Plugin action failed', error))
  }, [])

  const resetPluginAction = useCallback((pluginId: string) => {
    fetch(`${BACKEND_URL}/api/actions/${encodeURIComponent(pluginId)}/reset`, {
      method: 'POST',
      headers: authHeaders(),
    }).catch(error => console.error('[device] Plugin reset failed', error))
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
          ...authHeaders(),
        },
        body: JSON.stringify(payload),
      })
    } catch (e) {
      console.error('[device] Config update failed', e)
    }
  }

  const saveHtmlWidgetState = useCallback((widgetId: string, state: HtmlWidgetState) => {
    // Mantém o snapshot local atualizado imediatamente. Assim uma edição de config
    // feita antes do round-trip do Socket.IO não reenvia um layout com _state antigo.
    setLayout(current => {
      if (!current) return current
      let changed = false
      const widgets = current.widgets.map(widget => {
        if (widget.id !== widgetId || widget.type !== 'html') return widget
        if (htmlWidgetStatesEqual(widget._state, state)) return widget
        changed = true
        return { ...widget, _state: state }
      })
      return changed ? { ...current, widgets } : current
    })

    pendingHtmlStatesRef.current.set(widgetId, state)
    const previousTimer = htmlStateTimersRef.current.get(widgetId)
    if (previousTimer !== undefined) clearTimeout(previousTimer)

    const timer = window.setTimeout(() => {
      htmlStateTimersRef.current.delete(widgetId)
      const pendingState = pendingHtmlStatesRef.current.get(widgetId)
      const socket = socketRef.current
      if (!pendingState || !socket?.connected) return
      emitHtmlWidgetState(socket, widgetId, pendingState)
    }, HTML_STATE_DEBOUNCE_MS)
    htmlStateTimersRef.current.set(widgetId, timer)
  }, [emitHtmlWidgetState])

  return {
    layout,
    connection,
    activeProfile,
    feedback,
    pendingWidget,
    activity,
    display,
    handleAction,
    updateWidgetConfig,
    saveHtmlWidgetState,
    actionPackages,
    pressPluginAction,
    resetPluginAction,
  }
}
