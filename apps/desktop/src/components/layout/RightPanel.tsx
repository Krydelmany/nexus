import React, { useState, useEffect, useLayoutEffect, useRef, useCallback, useMemo } from 'react'
import type { WidgetType, HtmlWidget } from 'shared-types'
import { GRID_GEOMETRY } from 'shared-types'
import { DeviceMiniature } from '../widgets/DeviceMiniature'
import { DynamicPluginReviewModal } from '../widgets/DynamicPluginReviewModal'
import { HtmlConfigModal } from '../widgets/HtmlConfigModal'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import { ConfirmButton } from '../shared/ConfirmButton'
import type { PendingWidget, UserProfile, WidgetData } from '../../types/desktop'
import { SERVER_URL } from '../../config'
import { widgetRect } from '../../utils/gridPreview'
import { runCoreMutation } from './coreMutationGuard'
import { SkinSaveSection } from './SkinSaveSection'
import { StudioStatusBar } from '../widget-studio/StudioStatusBar'
import { layoutRevision } from '../widget-studio/widgetStudioState'
import { useDeviceAppearance } from '../../hooks/useDeviceAppearance'
import './right-panel.css'


function pad(n: number) {
  return String(Math.floor(n)).padStart(2, '0')
}

// SVG icons for each widget type (12×12 viewBox)
function WidgetTypeIcon({ type, color }: { type: WidgetType; color: string }) {
  const p: Record<WidgetType, React.ReactNode> = {
    button: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <rect x="0.5" y="0.5" width="11" height="11" rx="2.5" stroke={color} strokeWidth="1"/>
        <polygon points="4.5,3.5 9,6 4.5,8.5" fill={color}/>
      </svg>
    ),
    slider: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <line x1="1" y1="6" x2="11" y2="6" stroke={color} strokeWidth="1.2" strokeLinecap="round"/>
        <circle cx="7" cy="6" r="2" fill={color}/>
      </svg>
    ),
    text: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <line x1="1" y1="3" x2="11" y2="3" stroke={color} strokeWidth="1.2" strokeLinecap="round"/>
        <line x1="1" y1="6" x2="9" y2="6" stroke={color} strokeWidth="1.2" strokeLinecap="round"/>
        <line x1="1" y1="9" x2="7" y2="9" stroke={color} strokeWidth="1.2" strokeLinecap="round"/>
      </svg>
    ),
    timer: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <circle cx="6" cy="6.5" r="4.5" stroke={color} strokeWidth="1.1"/>
        <line x1="6" y1="6.5" x2="6" y2="3.5" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <line x1="6" y1="6.5" x2="8" y2="7.8" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <line x1="4.5" y1="1" x2="7.5" y2="1" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
      </svg>
    ),
    stat: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <rect x="1" y="7" width="2" height="4" rx="0.6" fill={color}/>
        <rect x="5" y="4" width="2" height="7" rx="0.6" fill={color}/>
        <rect x="9" y="1" width="2" height="10" rx="0.6" fill={color}/>
      </svg>
    ),
    media_player: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <circle cx="6" cy="6" r="5" stroke={color} strokeWidth="1.1"/>
        <circle cx="6" cy="6" r="1.8" fill={color}/>
        <line x1="6" y1="1" x2="6" y2="3.5" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
      </svg>
    ),
    html: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <polyline points="4,2.5 1,6 4,9.5" stroke={color} strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"/>
        <polyline points="8,2.5 11,6 8,9.5" stroke={color} strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"/>
        <line x1="5.5" y1="2" x2="6.5" y2="10" stroke={color} strokeWidth="1" strokeLinecap="round"/>
      </svg>
    ),
    system_monitor: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <rect x="1.5" y="1.5" width="9" height="9" rx="2" stroke={color} strokeWidth="1.1"/>
        <rect x="4.5" y="4.5" width="3" height="3" fill={color}/>
        <line x1="4.5" y1="0" x2="4.5" y2="1.5" stroke={color} strokeWidth="1"/>
        <line x1="7.5" y1="0" x2="7.5" y2="1.5" stroke={color} strokeWidth="1"/>
        <line x1="4.5" y1="10.5" x2="4.5" y2="12" stroke={color} strokeWidth="1"/>
        <line x1="7.5" y1="10.5" x2="7.5" y2="12" stroke={color} strokeWidth="1"/>
      </svg>
    ),
    pomodoro: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <circle cx="6" cy="6.5" r="4.5" stroke={color} strokeWidth="1.1"/>
        <line x1="6" y1="6.5" x2="6" y2="3.5" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <line x1="6" y1="6.5" x2="8.2" y2="7.5" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <circle cx="6" cy="1.2" r="1" fill={color}/>
      </svg>
    ),
    button_grid: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <rect x="1" y="1" width="4" height="4" rx="1" stroke={color} strokeWidth="1"/>
        <rect x="7" y="1" width="4" height="4" rx="1" stroke={color} strokeWidth="1"/>
        <rect x="1" y="7" width="4" height="4" rx="1" stroke={color} strokeWidth="1"/>
        <rect x="7" y="7" width="4" height="4" rx="1" stroke={color} strokeWidth="1"/>
      </svg>
    ),
    reminder: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <path d="M6 10.5C6 10.5 9 8.5 9 5.5C9 3.84315 7.65685 2.5 6 2.5C4.34315 2.5 3 3.84315 3 5.5C3 8.5 6 10.5 6 10.5Z" stroke={color} strokeWidth="1.1"/>
        <circle cx="6" cy="1.5" r="1" fill={color}/>
      </svg>
    ),
    weather: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <circle cx="4" cy="4" r="2" stroke={color} strokeWidth="1"/>
        <path d="M3 9.5H9A2 2 0 0 0 9 5.5C8.7 5.5 8.4 5.6 8.2 5.7A3 3 0 0 0 2.5 7C1.7 7.2 1 7.7 1 8.5C1 9.1 1.9 9.5 3 9.5Z" fill={color}/>
      </svg>
    ),
    clock: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <circle cx="6" cy="6" r="5" stroke={color} strokeWidth="1.1"/>
        <line x1="6" y1="6" x2="6" y2="3" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <line x1="6" y1="6" x2="8.2" y2="7.4" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
      </svg>
    ),
    stopwatch: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <circle cx="6" cy="7" r="4" stroke={color} strokeWidth="1.1"/>
        <line x1="6" y1="7" x2="6" y2="4.5" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <line x1="4.5" y1="1.5" x2="7.5" y2="1.5" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <line x1="6" y1="1.5" x2="6" y2="3" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
      </svg>
    ),
    battery: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <rect x="1" y="3.5" width="9" height="5" rx="1.2" stroke={color} strokeWidth="1.1"/>
        <line x1="11" y1="5" x2="11" y2="7" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <rect x="2.4" y="4.9" width="4" height="2.2" rx="0.5" fill={color}/>
      </svg>
    ),
    action_panel: (
      <svg width={11} height={11} viewBox="0 0 12 12" fill="none" style={{ flexShrink: 0 }}>
        <path d="M3.5 7V4.5a2.5 2.5 0 0 1 5 0V7z" stroke={color} strokeWidth="1.1" strokeLinejoin="round"/>
        <line x1="2.5" y1="7.5" x2="9.5" y2="7.5" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <line x1="5" y1="8" x2="5" y2="11" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
        <line x1="7" y1="8" x2="7" y2="10" stroke={color} strokeWidth="1.1" strokeLinecap="round"/>
      </svg>
    ),
  }
  return <>{p[type]}</>
}

const PANEL_OPEN_KEY = 'nexus_rightpanel_open_v1'
const HISTORY_OPEN_KEY = 'nexus_rightpanel_history_open_v1'

// Preferência de recolhido/expandido das seções (smart defaults): persiste
// entre sessões para o painel "saber" como o usuário gosta.
function loadPanelFlag(key: string, fallback: boolean): boolean {
  try {
    const saved = localStorage.getItem(key)
    if (saved === '1') return true
    if (saved === '0') return false
  } catch { /* localStorage indisponível — usa o padrão */ }
  return fallback
}

function useNow() {
  const [t, setT] = useState(new Date())
  useEffect(() => {
    const iv = setInterval(() => setT(new Date()), 1000)
    return () => clearInterval(iv)
  }, [])
  return t
}

// ── PluginItem ────────────────────────────────────────────────
/*
function PluginItem({ plugin }: { plugin: PluginDef }) {
  const { T } = useTheme()
  const [hovered, setHovered] = useState(false)
  const color = T[plugin.colorKey] as string

  return (
    <div
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 8,
        padding: '7px 10px',
        background: T.s2,
        border: `1px solid ${hovered ? T.borderV : T.border}`,
        borderRadius: 8,
        transition: 'border-color 0.3s ease',
        cursor: 'default',
      }}
    >
      {plugin.name === 'timer' && (
        <svg width="14" height="14" viewBox="0 0 14 14" style={{ flexShrink: 0 }}>
          <circle cx="7" cy="7" r="5" fill="none" stroke={`${color}30`} strokeWidth="2" />
          <circle
            cx="7" cy="7" r="5"
            fill="none"
            stroke={color}
            strokeWidth="2"
            strokeLinecap="round"
            strokeDasharray={`${2 * Math.PI * 5}`}
            strokeDashoffset={`${2 * Math.PI * 5 * 0.35}`}
            transform="rotate(-90 7 7)"
            style={{ animation: hovered ? 'timerRing 3s linear infinite' : 'none' }}
          />
        </svg>
      )}
      {plugin.name === 'http_monitor' && (
        <div style={{ display: 'flex', alignItems: 'flex-end', gap: 1.5, height: 12, flexShrink: 0 }}>
          {[4, 7, 10].map((h, j) => (
            <div key={j} style={{
              width: 3, height: h, borderRadius: 1,
              background: color,
              opacity: hovered ? 1 : 0.4,
              animation: hovered ? `signalBar 1.8s ease-in-out ${j * 0.3}s infinite` : 'none',
              transition: 'opacity 0.3s',
            }} />
          ))}
        </div>
      )}
      {plugin.name === 'media_control' && (
        <div style={{ display: 'flex', alignItems: 'flex-end', gap: 1.5, height: 12, flexShrink: 0 }}>
          {[0, 1, 2].map(j => (
            <div key={j} style={{
              width: 3,
              height: hovered ? undefined : 4,
              borderRadius: 1,
              background: color,
              animation: hovered ? `eq 0.9s ease-in-out ${j * 0.2}s infinite` : 'none',
              transition: 'height 0.2s',
            }} />
          ))}
        </div>
      )}
      {plugin.name === 'system_stats' && (
        <div style={{ display: 'flex', alignItems: 'flex-end', gap: 1, height: 12, flexShrink: 0 }}>
          {[8, 5, 10, 4, 9].map((h, j) => (
            <div key={j} style={{
              width: 2, height: h, borderRadius: 0.5,
              background: j % 2 === 0 ? color : `${color}60`,
              animation: hovered ? `actBar 2.2s ease-in-out ${j * 0.18}s infinite` : 'none',
              opacity: hovered ? 1 : 0.5,
              transition: 'opacity 0.3s',
            }} />
          ))}
        </div>
      )}
      <span style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 500, color: hovered ? T.t1 : T.t2, flex: 1, transition: 'color 0.2s' }}>
        {plugin.label}
      </span>
      <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
        <span style={{ width: 4, height: 4, borderRadius: '50%', background: hovered ? T.t2 : T.t4, transition: 'background 0.2s' }} />
        <span style={{
          fontFamily: T.sans, fontSize: 'calc(9px * var(--ui-scale, 1))', fontWeight: 500,
          color: hovered ? T.t2 : T.t4,
          letterSpacing: '0.04em',
          transition: 'color 0.2s',
        }}>
          ATIVO
        </span>
      </div>
    </div>
  )
}
*/

// ── LogEntry ──────────────────────────────────────────────────
interface LogEntry {
  text: string
  time: string
  accent: string
}

// ── RightPanel ────────────────────────────────────────────────
type RightPanelProps = {
  pendingActions: PendingWidget[]
  approveAction: (id: string, approved: boolean) => Promise<boolean>
  deviceWidgets: WidgetData[]
  currentColumns: number
  uiScale: number
  clearAllWidgets: (options?: { confirmed?: boolean }) => Promise<unknown>
  clearConfirm: boolean
  connected: boolean
  deviceConnected: boolean
  onRegenerate: (feedback: string) => void
  updateWidgetConfig: (widgetId: string, config: Record<string, string | number | boolean>) => Promise<void>
  showPreviewGrid: boolean
  activeProfile?: UserProfile | null
}

const MIN_WIDTH = 290
const MAX_WIDTH = 640

export function RightPanel({
  pendingActions,
  approveAction,
  deviceWidgets,
  currentColumns,
  uiScale,
  clearAllWidgets,
  clearConfirm,
  connected,
  deviceConnected,
  onRegenerate,
  updateWidgetConfig,
  showPreviewGrid,
  activeProfile,
}: RightPanelProps) {
  const { T } = useTheme()
  const now = useNow()
  const deviceAppearance = useDeviceAppearance()
  const [panelWidth, setPanelWidth] = useState(MIN_WIDTH)
  const [dragging, setDragging] = useState(false)
  const [log, setLog] = useState<LogEntry[]>([])
  const [handleHovered, setHandleHovered] = useState(false)
  const [modalActionId, setModalActionId] = useState<string | null>(null)
  const [configWidget, setConfigWidget] = useState<HtmlWidget | null>(null)
  const [historyCount, setHistoryCount] = useState(0)
  const [undoLoading, setUndoLoading] = useState(false)
  const [redoCount, setRedoCount] = useState(0)
  const [redoLoading, setRedoLoading] = useState(false)
  // Painel recolhível (despoluir): um único toggle recolhe a barra inteira
  // numa trilha fina; o histórico nasce recolhido. Tudo persiste em sessão.
  const [panelOpen, setPanelOpen] = useState(() => loadPanelFlag(PANEL_OPEN_KEY, true))
  const [historyOpen, setHistoryOpen] = useState(() => loadPanelFlag(HISTORY_OPEN_KEY, false))

  const persistPanelFlag = (key: string, value: boolean, setValue: (value: boolean) => void) => {
    setValue(value)
    try { localStorage.setItem(key, value ? '1' : '0') } catch { /* ok sem persistir */ }
  }

  // Calm tech: atenção vira badge na trilha, sem reabrir à força. Só com o
  // servidor reachable faz sentido chamar (offline, nada é acionável).
  const dynamicPendingCount = connected ? pendingActions.filter(action => action.isDynamic).length : 0
  const panelAttention = dynamicPendingCount > 0
    ? `${dynamicPendingCount} revisão${dynamicPendingCount === 1 ? '' : 'ões'} pendente${dynamicPendingCount === 1 ? '' : 's'}`
    : connected && !deviceConnected
      ? 'Dispositivo offline'
      : null
  const connectedRef = useRef(connected)

  useLayoutEffect(() => {
    connectedRef.current = connected
  }, [connected])

  const activeModalAction = pendingActions.find(a => a.id === modalActionId) ?? null

  const isDragging = useRef(false)
  const dragStartX = useRef(0)
  const dragStartWidth = useRef(MIN_WIDTH)

  const isExpanded = panelWidth > 380
  const deviceStatus = !connected
    ? 'Status do dispositivo indisponível'
    : deviceConnected ? 'Dispositivo online' : 'Dispositivo offline'
  const offlineActionDescription = 'Ações de layout ficam disponíveis quando o Nexus Core estiver conectado.'
  const offlineActionsId = 'right-panel-offline-actions'
  const emptyPreview = (
    <div className="rp-empty">
      <NexusLogo size={30} color="currentColor" />
      <span className="rp-empty__title">Seu dispositivo começa aqui</span>
      <span className="rp-empty__hint">Peça um widget no chat</span>
    </div>
  )

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!isDragging.current) return
      const delta = dragStartX.current - e.clientX
      const newW = Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, dragStartWidth.current + delta))
      setPanelWidth(newW)
    }
    const onUp = () => {
      isDragging.current = false
      setDragging(false)
    }
    document.addEventListener('mousemove', onMove)
    document.addEventListener('mouseup', onUp)
    return () => {
      document.removeEventListener('mousemove', onMove)
      document.removeEventListener('mouseup', onUp)
    }
  }, [])

  const refreshHistoryCount = useCallback(() => {
    fetch(`${SERVER_URL}/api/layout/history`)
      .then(r => r.json())
      .then(d => {
        setHistoryCount(d.count ?? 0)
        setRedoCount(d.redo_count ?? 0)
      })
      .catch(error => {
        console.warn('[RightPanel] Não foi possível carregar o histórico do layout.', error)
      })
  }, [])

  // Só mudanças estruturais reconsultam o histórico; ticks chegam a cada segundo.
  const historyKey = useMemo(() => layoutRevision(deviceWidgets), [deviceWidgets])
  useEffect(() => {
    if (connected) refreshHistoryCount()
  }, [connected, refreshHistoryCount, historyKey])

  useEffect(() => {
    if (connected) return
    setModalActionId(null)
    setConfigWidget(null)
  }, [connected])

  const handleUndo = useCallback(() => runCoreMutation(connectedRef.current, async () => {
    if (undoLoading || historyCount === 0) return
    setUndoLoading(true)
    try {
      const res = await fetch(`${SERVER_URL}/api/layout/rollback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ steps: 1 }),
      })
      const d = await res.json() as { status?: string; message?: string }
      if (!res.ok || d.status !== 'ok') {
        throw new Error(d.message || 'O servidor não conseguiu desfazer a última operação.')
      }
      setLog(prev => [{
        text: 'Última operação desfeita',
        time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
        accent: T.violet2,
      }, ...prev.slice(0, 4)])
      setHistoryCount(c => Math.max(0, c - 1))
      setRedoCount(c => c + 1)
    } catch (error) {
      setLog(prev => [{
        text: error instanceof Error ? error.message : 'Não foi possível desfazer a última operação.',
        time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
        accent: T.rose,
      }, ...prev.slice(0, 4)])
    } finally {
      setUndoLoading(false)
    }
  }), [undoLoading, historyCount, now, T.rose, T.violet2])

  const handleRedo = useCallback(() => runCoreMutation(connectedRef.current, async () => {
    if (redoLoading || redoCount === 0) return
    setRedoLoading(true)
    try {
      const res = await fetch(`${SERVER_URL}/api/layout/redo`, { method: 'POST' })
      const d = await res.json() as { status?: string; message?: string }
      if (!res.ok || d.status !== 'ok') {
        throw new Error(d.message || 'O servidor não conseguiu refazer a última operação.')
      }
      setLog(prev => [{
        text: 'Última operação refeita',
        time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
        accent: T.green,
      }, ...prev.slice(0, 4)])
      setRedoCount(c => Math.max(0, c - 1))
      setHistoryCount(c => c + 1)
    } catch (error) {
      setLog(prev => [{
        text: error instanceof Error ? error.message : 'Não foi possível refazer a última operação.',
        time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
        accent: T.rose,
      }, ...prev.slice(0, 4)])
    } finally {
      setRedoLoading(false)
    }
  }), [redoLoading, redoCount, now, T.green, T.rose])

  const handleDragStart = (e: React.MouseEvent) => {
    isDragging.current = true
    setDragging(true)
    dragStartX.current = e.clientX
    dragStartWidth.current = panelWidth
    e.preventDefault()
  }

  const handleApprove = (id: string, approved: boolean) => runCoreMutation(connectedRef.current, async () => {
    setModalActionId(null)
    const action = pendingActions.find(a => a.id === id)
    const succeeded = await approveAction(id, approved)
    if (action) {
      setLog(prev => [{
        text: `${action.actionName} ${approved ? (succeeded ? 'aprovado e enviado' : 'falhou ao enviar') : 'rejeitado'}`,
        time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
        accent: approved && succeeded ? T.green : T.rose,
      }, ...prev.slice(0, 4)])
    }
    if (approved && succeeded) refreshHistoryCount()
  })

  const handleClear = () => runCoreMutation(connectedRef.current, clearAllWidgets)
  const handleOpenReview = (id: string) => runCoreMutation(connectedRef.current, () => setModalActionId(id))
  const handleRegenerate = (feedback: string) => runCoreMutation(connectedRef.current, () => {
    onRegenerate(feedback)
    setModalActionId(null)
  })
  const handleEditConfig = (widget: HtmlWidget) => runCoreMutation(connectedRef.current, () => setConfigWidget(widget))
  const handleSaveConfig = (widgetId: string, config: Record<string, string | number | boolean>) => (
    runCoreMutation(connectedRef.current, () => updateWidgetConfig(widgetId, config)) ?? Promise.resolve()
  )

  const toggleExpand = () => {
    setPanelWidth(isExpanded ? MIN_WIDTH : MAX_WIDTH)
  }

  return (
    <div className="right-panel" style={{ position: 'relative', display: 'flex', flexShrink: 0 }}>
      <div style={{
        width: panelOpen ? panelWidth : 44,
        overflow: 'hidden',
        flexShrink: 0,
        display: 'flex',
        transition: 'width 0.3s cubic-bezier(0.32,0.72,0,1)',
      }}>
      {panelOpen ? (
      <>
      {/* Drag handle */}
      <div
        onMouseDown={handleDragStart}
        onMouseEnter={() => setHandleHovered(true)}
        onMouseLeave={() => setHandleHovered(false)}
        style={{
          position: 'absolute',
          left: 0,
          top: 0,
          bottom: 0,
          width: 6,
          cursor: 'col-resize',
          zIndex: 10,
          background: handleHovered ? T.s3 : 'transparent',
          transition: 'background 0.2s',
        }}
      >
        {handleHovered && (
          <div style={{
            position: 'absolute',
            left: 2,
            top: 0,
            bottom: 0,
            width: 2,
            background: T.t3,
            borderRadius: 1,
            opacity: 0.6,
          }} />
        )}
      </div>

      {/* Main panel column */}
      <div
        className="rp-panel nscroll"
        style={{
          width: panelWidth,
          background: T.s1,
          display: 'flex',
          flexDirection: 'column',
          overflowY: 'auto',
          borderLeft: `1px solid ${T.border}`,
          transition: dragging ? 'none' : 'width 0.3s cubic-bezier(0.32,0.72,0,1)',
          userSelect: dragging ? 'none' : undefined,
        }}
      >
        <div className="rp-section rp-device">
          <div className="rp-head">
            <h2 className="rp-title">
              Dispositivo
              <span className="rp-count">{deviceWidgets.length} widget{deviceWidgets.length === 1 ? '' : 's'}</span>
            </h2>
            <button
              type="button"
              className="rp-icon-btn rp-icon-btn--widen"
              onClick={toggleExpand}
              title={isExpanded ? 'Estreitar painel' : 'Alargar painel'}
              aria-label={isExpanded ? 'Estreitar visualização do dispositivo' : 'Alargar visualização do dispositivo'}
              aria-expanded={isExpanded}
            >
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                {isExpanded
                  ? <><path className="rp-arrow rp-arrow--in-a" d="M4 14h6v6M10 14l-6 6" /><path className="rp-arrow rp-arrow--in-b" d="M20 10h-6V4M14 10l6-6" /></>
                  : <><path className="rp-arrow rp-arrow--out-a" d="M15 3h6v6M21 3l-7 7" /><path className="rp-arrow rp-arrow--out-b" d="M9 21H3v-6M3 21l7-7" /></>}
              </svg>
            </button>
            <button
              type="button"
              className="rp-icon-btn rp-icon-btn--dock"
              onClick={() => persistPanelFlag(PANEL_OPEN_KEY, false, setPanelOpen)}
              title="Recolher painel lateral"
              aria-label="Recolher painel lateral"
              aria-expanded={true}
            >
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                {/* Panel-dock metaphor (lucide panel-right-close): a frame beats a bare chevron next to the width toggle. */}
                <rect x="3" y="3" width="18" height="18" rx="2" />
                <path d="M15 3v18" />
                <path className="rp-dock-chevron" d="m8 9 3 3-3 3" />
              </svg>
            </button>
          </div>

          <div role="status" aria-live="polite" className="rp-status">
            <span className="rp-status__item" data-state={connected ? 'ok' : 'down'}>
              <span className="rp-status__dot" aria-hidden="true" />
              {connected ? 'Servidor conectado' : 'Servidor offline'}
            </span>
            <span className="rp-status__item" data-state={!connected ? 'unknown' : deviceConnected ? 'live' : 'down'}>
              <span className="rp-status__dot" aria-hidden="true" />
              {deviceStatus}
            </span>
          </div>
          {!connected && (
            <p id={offlineActionsId} className="rp-note">{offlineActionDescription}</p>
          )}

          {/* Prévia do dispositivo: estreito = minimapa nas proporções reais; largo = miniatura fiel. */}
          {isExpanded ? (
            <div className="rp-preview rp-preview--wide">
              {deviceWidgets.length === 0 ? (
                <div className="rp-screen rp-screen--empty" data-mode={deviceAppearance.mode}>{emptyPreview}</div>
              ) : (
                <DeviceMiniature
                  widgets={deviceWidgets}
                  columns={currentColumns}
                  uiScale={uiScale}
                  onEditConfig={connected ? handleEditConfig : undefined}
                  showGrid={showPreviewGrid}
                  header={<StudioStatusBar connected={connected && deviceConnected} profile={activeProfile} />}
                />
              )}
            </div>
          ) : (
            <div
              className="rp-preview rp-preview--compact"
              onClick={toggleExpand}
              onKeyDown={event => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  toggleExpand()
                }
              }}
              role="button"
              tabIndex={0}
              aria-label="Expandir visualização do dispositivo"
              title="Expandir visualização do dispositivo"
            >
              <div className="rp-screen" data-mode={deviceAppearance.mode} data-empty={deviceWidgets.length === 0 || undefined}>
                {deviceWidgets.length === 0 ? (
                  emptyPreview
                ) : (() => {
                  // Minimapa: cada bloco na posição e no tamanho REAIS do widget, sobre
                  // a proporção da tela do device (800×450 de grade, 4 linhas) — assim
                  // um card 2×2 continua quadrado-ish como no aparelho. Para ver o
                  // visual de verdade (skins, fundo), o painel largo mostra a miniatura.
                  const cols = Math.max(2, currentColumns)
                  const rects = deviceWidgets.map(widgetRect)
                  const gridStyle: React.CSSProperties = {
                    display: 'grid',
                    gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
                    gridTemplateRows: `repeat(${GRID_GEOMETRY.ROWS}, minmax(0, 1fr))`,
                    gap: 4,
                    padding: 4,
                  }
                  return (
                    <div style={{
                      position: 'relative',
                      aspectRatio: `${GRID_GEOMETRY.STAGE_WIDTH} / ${GRID_GEOMETRY.STAGE_HEIGHT - GRID_GEOMETRY.STATUS_BAR_HEIGHT}`,
                    }}>
                      {showPreviewGrid && (
                        <div aria-hidden="true" className="rp-minimap__guide" style={{ ...gridStyle, position: 'absolute', inset: 0 }}>
                          {Array.from({ length: cols * GRID_GEOMETRY.ROWS }, (_, index) => (
                            <span key={index} style={{ borderRadius: 5, border: '1px dashed currentColor' }} />
                          ))}
                        </div>
                      )}
                      <div style={{ ...gridStyle, position: 'absolute', inset: 0 }}>
                        {deviceWidgets.map((w, i) => {
                          const r = rects[i]
                          return (
                            <div
                              key={w.id ?? i}
                              className="rp-minimap__block"
                              data-minimap-widget={w.type}
                              style={{
                                '--rp-i': i,
                                gridColumn: `${Math.min(r.x, cols - 1) + 1} / span ${Math.max(1, Math.min(r.w, cols - Math.min(r.x, cols - 1)))}`,
                                gridRow: `${r.y + 1} / span ${r.h}`,
                              } as React.CSSProperties}
                            >
                              <WidgetTypeIcon type={w.type} color="currentColor" />
                            </div>
                          )
                        })}
                      </div>
                    </div>
                  )
                })()}
              </div>
              <div className="rp-preview__footer">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M15 3h6v6M21 3l-7 7M9 21H3v-6M3 21l7-7" />
                </svg>
                Ver em tamanho completo
                <svg className="rp-preview__chevron" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M9 18l6-6-6-6" />
                </svg>
              </div>
            </div>
          )}

          {(historyCount > 0 || redoCount > 0) && (
            <div className="rp-actions">
              <button
                type="button"
                className="rp-action rp-action--undo"
                onClick={handleUndo}
                disabled={!connected || historyCount === 0 || undoLoading}
                aria-busy={undoLoading || undefined}
                aria-describedby={!connected ? offlineActionsId : undefined}
                title={!connected ? offlineActionDescription : historyCount > 0 ? `Desfazer (${historyCount} passo${historyCount !== 1 ? 's' : ''} disponível${historyCount !== 1 ? 'is' : ''})` : 'Sem histórico para desfazer'}
              >
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="m9 14-5-5 5-5" />
                  <path d="M20 20v-7a4 4 0 00-4-4H4" />
                </svg>
                Desfazer
              </button>
              <button
                type="button"
                className="rp-action rp-action--redo"
                onClick={handleRedo}
                disabled={!connected || redoCount === 0 || redoLoading}
                aria-busy={redoLoading || undefined}
                aria-describedby={!connected ? offlineActionsId : undefined}
                title={!connected ? offlineActionDescription : redoCount > 0 ? `Refazer (${redoCount} passo${redoCount !== 1 ? 's' : ''} disponível${redoCount !== 1 ? 'is' : ''})` : 'Sem operação para refazer'}
              >
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="m15 14 5-5-5-5" />
                  <path d="M4 20v-7a4 4 0 014-4h12" />
                </svg>
                Refazer
              </button>
            </div>
          )}

          {deviceWidgets.length > 0 && (
            <ConfirmButton
              variant="block"
              className="rp-clear"
              armed={clearConfirm}
              idleLabel="Limpar todos os widgets"
              armedLabel="Confirmar limpeza"
              onClick={handleClear}
              disabled={!connected}
              aria-describedby={!connected ? offlineActionsId : undefined}
              title={!connected ? offlineActionDescription : undefined}
            />
          )}
        </div>

        {/* Dynamic widgets need a code review; ordinary approvals stay in the chat. */}
        {pendingActions.some(action => action.isDynamic) && (
          <div className="rp-section">
            <h3 className="rp-subtitle">Revisão de código</h3>
            <div className="rp-reviews">
              {pendingActions.filter(action => action.isDynamic).map(p => (
                <div key={p.id} className="rp-review">
                  <div className="rp-review__name">{p.actionName}</div>
                  <button
                    type="button"
                    className="nx-btn nx-btn--soft"
                    onClick={() => handleOpenReview(p.id)}
                    disabled={!connected}
                    aria-describedby={!connected ? offlineActionsId : undefined}
                    title={!connected ? offlineActionDescription : undefined}
                  >Revisar código</button>
                </div>
              ))}
            </div>
          </div>
        )}

        <SkinSaveSection widgets={deviceWidgets} />

        {/* Histórico — recolhido por padrão; Desfazer/Refazer continuam no bloco do dispositivo */}
        <div className="rp-section rp-history">
          <button
            type="button"
            className="rp-history__toggle"
            onClick={() => persistPanelFlag(HISTORY_OPEN_KEY, !historyOpen, setHistoryOpen)}
            title={historyOpen ? 'Recolher histórico' : 'Expandir histórico'}
            aria-label={historyOpen ? 'Recolher histórico' : 'Expandir histórico'}
            aria-expanded={historyOpen}
          >
            <span className="rp-subtitle">Histórico</span>
            {log.length > 0 && <span className="rp-count">{log.length}</span>}
            <svg className="rp-history__chevron" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <polyline points="6 9 12 15 18 9" />
            </svg>
          </button>
          {historyOpen && (log.length === 0 ? (
            <div className="rp-history__empty">Nenhuma ação registrada</div>
          ) : (
            <ol className="rp-history__list">
              {log.map((l, i) => (
                <li key={`${l.time}-${l.text}-${i}`} className="rp-history__item" style={{ '--rp-accent': l.accent } as React.CSSProperties}>
                  <span className="rp-history__dot" aria-hidden="true" />
                  <span className="rp-history__text">{l.text}</span>
                  <span className="rp-history__time">{l.time}</span>
                </li>
              ))}
            </ol>
          ))}
        </div>
      </div>
      </>
      ) : (
      <div className="rp-rail" style={{ background: T.s1 }}>
        <button
          type="button"
          className="rp-icon-btn rp-icon-btn--dock"
          onClick={() => persistPanelFlag(PANEL_OPEN_KEY, true, setPanelOpen)}
          title="Expandir painel lateral"
          aria-label="Expandir painel lateral"
          aria-expanded={false}
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            {/* Panel-dock open (lucide panel-right-open). */}
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <path d="M15 3v18" />
            <path className="rp-dock-chevron rp-dock-chevron--open" d="m10 15-3-3 3-3" />
          </svg>
        </button>
        {panelAttention && (
          <span
            role="status"
            className="rp-rail__alert"
            data-kind={dynamicPendingCount > 0 ? 'review' : 'offline'}
            title={panelAttention}
            aria-label={panelAttention}
          />
        )}
      </div>
      )}
      </div>

      {/* DynamicPluginReviewModal — for ai_dynamic pending actions */}
      {connected && activeModalAction?.isDynamic && (
        <DynamicPluginReviewModal
          action={activeModalAction}
          onApprove={() => { void handleApprove(activeModalAction.id, true) }}
          onReject={() => { void handleApprove(activeModalAction.id, false) }}
          onRegenerate={handleRegenerate}
        />
      )}

      {/* HtmlConfigModal — for HTML widget config editing */}
      {connected && configWidget && (
        <HtmlConfigModal
          widget={configWidget}
          onSave={handleSaveConfig}
          onClose={() => setConfigWidget(null)}
        />
      )}
    </div>
  )
}
