import React, { useState, useEffect, useRef, useCallback } from 'react'
import type {
  WidgetType, HtmlWidget,
  TimerWidget as TimerWidgetData,
  StatWidget as StatWidgetData,
  MediaPlayerWidget as MediaPlayerWidgetData,
  SliderWidget as SliderWidgetData,
  TextWidget as TextWidgetData,
} from 'shared-types'
import { DEFAULT_WIDGET_SIZE, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import { DeviceWidget } from '../widgets/DeviceWidget'
import { DynamicPluginReviewModal } from '../widgets/DynamicPluginReviewModal'
import { HtmlConfigModal } from '../widgets/HtmlConfigModal'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import type { PendingWidget, WidgetData } from '../../types/desktop'
import type { Theme } from '../../themes'
import { SERVER_URL } from '../../config'


const WIDGET_ACCENT: Partial<Record<WidgetType, keyof Theme>> = {
  timer: 'amber',
  pomodoro: 'amber',
  stat: 'cyan',
  media_player: 'green',
  text: 'violet2',
  slider: 'green',
  button: 'violet2',
  html: 'violet2',
}

interface PluginDef {
  name: string
  label: string
  colorKey: keyof Theme
}

const PLUGIN_LIST: PluginDef[] = [
  { name: 'timer', label: 'Timer Plugin', colorKey: 'amber' },
  { name: 'http_monitor', label: 'HTTP Monitor', colorKey: 'cyan' },
  { name: 'media_control', label: 'Media Control', colorKey: 'green' },
  { name: 'system_stats', label: 'System Stats', colorKey: 'violet2' },
]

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
  }
  return <>{p[type]}</>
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
      <span style={{ fontFamily: T.sans, fontSize: 11, fontWeight: 500, color: hovered ? T.t1 : T.t2, flex: 1, transition: 'color 0.2s' }}>
        {plugin.label}
      </span>
      <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
        <span style={{ width: 4, height: 4, borderRadius: '50%', background: hovered ? T.t2 : T.t4, transition: 'background 0.2s' }} />
        <span style={{
          fontFamily: T.mono, fontSize: 9, fontWeight: 500,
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

// ── LogEntry ──────────────────────────────────────────────────
interface LogEntry {
  text: string
  time: string
  accent: string
}

// ── MiniWidget ────────────────────────────────────────────────
function MiniWidget({ w, T, accent }: { w: WidgetData; T: Theme; accent: string }) {
  const truncate: React.CSSProperties = { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }

  if (w.type === 'media_player') {
    const mp = w as MediaPlayerWidgetData
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: 5, overflow: 'hidden' }}>
        {mp.thumbnail_b64 ? (
          <img
            src={`data:image/jpeg;base64,${mp.thumbnail_b64}`}
            style={{ width: 26, height: 26, borderRadius: 3, flexShrink: 0, objectFit: 'cover' }}
          />
        ) : (
          <span style={{ width: 26, height: 26, borderRadius: 3, background: `${accent}22`, flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <WidgetTypeIcon type={w.type} color={accent} />
          </span>
        )}
        <div style={{ flex: 1, overflow: 'hidden' }}>
          <div style={{ ...truncate, fontSize: 9, color: T.t1 }}>{mp.title || '—'}</div>
          <div style={{ ...truncate, fontSize: 8, color: T.t4 }}>{mp.artist || '—'}</div>
        </div>
        <span style={{ width: 5, height: 5, borderRadius: '50%', background: mp.playing ? T.green : T.t4, flexShrink: 0 }} />
      </div>
    )
  }

  if (w.type === 'timer') {
    const tm = w as TimerWidgetData
    const r = tm.remaining ?? 0
    const mmss = `${pad(r / 60)}:${pad(r % 60)}`
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          <WidgetTypeIcon type={w.type} color={accent} />
          <span style={{ fontSize: 8, color: T.t4, flex: 1, ...truncate }}>{w.label || 'timer'}</span>
          <span style={{ width: 4, height: 4, borderRadius: '50%', background: tm.running ? accent : T.t4, flexShrink: 0 }} />
        </div>
        <span style={{ fontFamily: T.mono, fontSize: 14, color: accent, lineHeight: 1 }}>{mmss}</span>
      </div>
    )
  }

  if (w.type === 'stat') {
    const st = w as StatWidgetData
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          <WidgetTypeIcon type={w.type} color={accent} />
          <span style={{ fontSize: 8, color: T.t4, flex: 1, ...truncate }}>{w.label || 'stat'}</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 2 }}>
          <span style={{ fontFamily: T.mono, fontSize: 13, color: T.t1, ...truncate }}>{st.value}</span>
          {st.unit && <span style={{ fontFamily: T.mono, fontSize: 8, color: T.t4, flexShrink: 0 }}>{st.unit}</span>}
        </div>
      </div>
    )
  }

  if (w.type === 'text') {
    const tx = w as TextWidgetData
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          <WidgetTypeIcon type={w.type} color={accent} />
          <span style={{ fontSize: 8, color: T.t4, flex: 1, ...truncate }}>{w.label || 'text'}</span>
        </div>
        <span style={{ fontSize: 9, color: T.t2, ...truncate }}>{tx.content?.split('\n')[0] || '—'}</span>
      </div>
    )
  }

  if (w.type === 'slider') {
    const sl = w as SliderWidgetData
    const pct = sl.max > sl.min ? (sl.value - sl.min) / (sl.max - sl.min) : 0
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          <WidgetTypeIcon type={w.type} color={accent} />
          <span style={{ fontSize: 8, color: T.t4, flex: 1, ...truncate }}>{w.label || 'slider'}</span>
          <span style={{ fontFamily: T.mono, fontSize: 8, color: T.t1, flexShrink: 0 }}>{sl.value}</span>
        </div>
        <div style={{ height: 3, background: `${accent}22`, borderRadius: 2 }}>
          <div style={{ height: '100%', width: `${Math.round(pct * 100)}%`, background: accent, borderRadius: 2 }} />
        </div>
      </div>
    )
  }

  // button / html / fallback
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
      <WidgetTypeIcon type={w.type} color={accent} />
      <span style={{ fontSize: 9, color: T.t3, ...truncate }}>{w.label || w.type}</span>
    </div>
  )
}

// ── RightPanel ────────────────────────────────────────────────
type RightPanelProps = {
  pendingActions: PendingWidget[]
  approveAction: (id: string, approved: boolean) => Promise<void>
  deviceWidgets: WidgetData[]
  currentColumns: number
  clearAllWidgets: () => Promise<void>
  clearConfirm: boolean
  connected: boolean
  onRegenerate: (feedback: string) => void
  updateWidgetConfig: (widgetId: string, config: Record<string, string | number | boolean>) => Promise<void>
}

const MIN_WIDTH = 290
const MAX_WIDTH = 640
const EXPANDED_WIDTH = 520

export function RightPanel({
  pendingActions,
  approveAction,
  deviceWidgets,
  currentColumns,
  clearAllWidgets,
  clearConfirm,
  connected,
  onRegenerate,
  updateWidgetConfig,
}: RightPanelProps) {
  const { T } = useTheme()
  const now = useNow()
  const [panelWidth, setPanelWidth] = useState(MIN_WIDTH)
  const [dragging, setDragging] = useState(false)
  const [log, setLog] = useState<LogEntry[]>([])
  const [handleHovered, setHandleHovered] = useState(false)
  const [modalActionId, setModalActionId] = useState<string | null>(null)
  const [configWidget, setConfigWidget] = useState<HtmlWidget | null>(null)
  const [currentModel, setCurrentModel] = useState<{ id: string; label: string } | null>(null)
  const [availableModels, setAvailableModels] = useState<{ id: string; label: string }[]>([])
  const [modelPickerOpen, setModelPickerOpen] = useState(false)
  const [modelSwitching, setModelSwitching] = useState(false)
  const [historyCount, setHistoryCount] = useState(0)
  const [undoLoading, setUndoLoading] = useState(false)
  const [savedSkins, setSavedSkins] = useState<Array<{ id: string; name: string; widget_type: string; created_at: string; html_length?: number }>>([])
  const [skinsExpanded, setSkinsExpanded] = useState(true)
  const [skinTab, setSkinTab] = useState<'media_player' | 'system_monitor'>('media_player')
  const [savingWidgetId, setSavingWidgetId] = useState<string | null>(null)
  const [skinNameInput, setSkinNameInput] = useState('')
  const [skinSaving, setSkinSaving] = useState(false)

  const activeModalAction = pendingActions.find(a => a.id === modalActionId) ?? null

  const isDragging = useRef(false)
  const dragStartX = useRef(0)
  const dragStartWidth = useRef(MIN_WIDTH)

  const isExpanded = panelWidth > 380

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

  useEffect(() => {
    fetch(`${SERVER_URL}/api/model`)
      .then(r => r.json())
      .then(d => {
        setCurrentModel({ id: d.current_model, label: d.current_label })
        setAvailableModels(d.available)
      })
      .catch(() => {})
  }, [])

  const refreshHistoryCount = useCallback(() => {
    fetch(`${SERVER_URL}/api/layout/history`)
      .then(r => r.json())
      .then(d => setHistoryCount(d.count ?? 0))
      .catch(() => {})
  }, [])

  useEffect(() => { refreshHistoryCount() }, [refreshHistoryCount])

  const refreshSkins = useCallback(() => {
    fetch(`${SERVER_URL}/api/skins`)
      .then(r => r.json())
      .then(d => setSavedSkins(d.skins ?? []))
      .catch(() => {})
  }, [])

  useEffect(() => { refreshSkins() }, [refreshSkins])

  const hasSkin = (w: WidgetData) => !!(w as Record<string, unknown>)._skin_html

  const handleSaveSkin = async () => {
    if (!savingWidgetId || !skinNameInput.trim()) return
    setSkinSaving(true)
    try {
      await fetch(`${SERVER_URL}/api/skins`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ widget_id: savingWidgetId, name: skinNameInput.trim() }),
      })
      refreshSkins()
      setSavingWidgetId(null)
      setSkinNameInput('')
    } catch {}
    setSkinSaving(false)
  }

  const handleApplySkin = async (skinId: string, widgetType: string) => {
    const target = deviceWidgets.find(w => w.type === widgetType)
    if (!target?.id) return
    try {
      await fetch(`${SERVER_URL}/api/skins/${skinId}/apply`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ widget_id: target.id }),
      })
      refreshHistoryCount()
    } catch {}
  }

  const handleDeleteSkin = async (skinId: string) => {
    try {
      await fetch(`${SERVER_URL}/api/skins/${skinId}`, { method: 'DELETE' })
      setSavedSkins(prev => prev.filter(s => s.id !== skinId))
    } catch {}
  }

  const handleUndo = useCallback(async () => {
    if (undoLoading || historyCount === 0) return
    setUndoLoading(true)
    try {
      const res = await fetch(`${SERVER_URL}/api/layout/rollback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ steps: 1 }),
      })
      const d = await res.json()
      if (d.status === 'ok') {
        setLog(prev => [{
          text: 'Última operação desfeita',
          time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
          accent: T.violet2,
        }, ...prev.slice(0, 4)])
        setHistoryCount(c => Math.max(0, c - 1))
      }
    } catch {}
    setUndoLoading(false)
  }, [undoLoading, historyCount, now, T.violet2])

  const switchModel = useCallback(async (modelId: string) => {
    setModelSwitching(true)
    setModelPickerOpen(false)
    try {
      const res = await fetch(`${SERVER_URL}/api/model`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model_id: modelId }),
      })
      const d = await res.json()
      if (d.status === 'ok') setCurrentModel({ id: d.current_model, label: d.label })
    } catch {}
    setModelSwitching(false)
  }, [])

  const handleDragStart = (e: React.MouseEvent) => {
    isDragging.current = true
    setDragging(true)
    dragStartX.current = e.clientX
    dragStartWidth.current = panelWidth
    e.preventDefault()
  }

  const handleApprove = async (id: string, approved: boolean) => {
    const action = pendingActions.find(a => a.id === id)
    if (action) {
      setLog(prev => [{
        text: `${action.actionName} ${approved ? 'aprovado e enviado' : 'rejeitado'}`,
        time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
        accent: approved ? T.green : T.rose,
      }, ...prev.slice(0, 4)])
    }
    await approveAction(id, approved)
    if (approved) refreshHistoryCount()
  }

  const toggleExpand = () => {
    setPanelWidth(isExpanded ? MIN_WIDTH : EXPANDED_WIDTH)
  }

  return (
    <div style={{ position: 'relative', display: 'flex', flexShrink: 0 }}>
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
          background: handleHovered ? `${T.violet2}22` : 'transparent',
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
            background: T.violet2,
            borderRadius: 1,
            opacity: 0.6,
          }} />
        )}
      </div>

      {/* Main panel column */}
      <div
        className="nscroll"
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
        {/* DISPOSITIVO header */}
        <div style={{ padding: '16px 16px 12px', flexShrink: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
            <span style={{ fontFamily: T.mono, fontSize: 11, color: T.t3, letterSpacing: '0.14em' }}>DISPOSITIVO</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                <span style={{ width: 5, height: 5, borderRadius: '50%', background: connected ? T.green : T.rose, boxShadow: `0 0 5px ${connected ? T.green : T.rose}` }} />
                <span style={{ fontFamily: T.mono, fontSize: 10, color: connected ? T.green : T.rose }}>
                  {connected ? 'CONECTADO' : 'OFFLINE'}
                </span>
              </div>
              <button
                onClick={handleUndo}
                disabled={historyCount === 0 || undoLoading}
                title={historyCount > 0 ? `Desfazer (${historyCount} passo${historyCount !== 1 ? 's' : ''} disponíve${historyCount !== 1 ? 'is' : 'l'})` : 'Sem histórico para desfazer'}
                style={{
                  width: 22, height: 22, borderRadius: 6,
                  background: T.s3,
                  border: `1px solid ${historyCount > 0 ? T.borderV : T.border}`,
                  color: historyCount > 0 ? T.violet2 : T.t3,
                  cursor: historyCount > 0 ? 'pointer' : 'not-allowed',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  transition: 'all 0.2s',
                  opacity: undoLoading ? 0.5 : 1,
                }}
              >
                <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M3 7v6h6" />
                  <path d="M21 17a9 9 0 00-9-9 9 9 0 00-6 2.3L3 13" />
                </svg>
              </button>
              <button
                onClick={toggleExpand}
                title={isExpanded ? 'Recolher' : 'Expandir layout'}
                style={{
                  width: 22, height: 22, borderRadius: 6,
                  background: T.s3,
                  border: `1px solid ${isExpanded ? T.borderV : T.border}`,
                  color: isExpanded ? T.violet2 : T.t3,
                  cursor: 'pointer',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  transition: 'all 0.2s',
                }}
              >
                <svg
                  width="10" height="10" viewBox="0 0 24 24"
                  fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"
                  style={{
                    transform: isExpanded ? 'rotate(180deg)' : 'rotate(0deg)',
                    transition: 'transform 0.3s cubic-bezier(0.32,0.72,0,1)',
                  }}
                >
                  <polyline points="15 18 9 12 15 6" />
                </svg>
              </button>
            </div>
          </div>

          {/* Device preview */}
          {isExpanded ? (
            <div>
              <div style={{
                background: '#070709',
                borderRadius: 10,
                padding: 8,
                border: '1px solid rgba(255,255,255,0.07)',
                position: 'relative',
                boxShadow: '0 8px 40px rgba(0,0,0,0.5)',
              }}>
                <div style={{
                  position: 'absolute',
                  bottom: -1, left: '50%', transform: 'translateX(-50%)',
                  width: 50, height: 1.5,
                  background: T.violet, borderRadius: 1,
                  boxShadow: `0 0 20px ${T.violet}`,
                  animation: 'led 3.5s ease-in-out infinite',
                }} />
                {(() => {
                  // Grid responsivo: ocupa toda a largura disponível, sem transform scale.
                  // Células têm altura proporcional à largura (3:4).
                  // Container fixo em 2 linhas de células + padding — não cresce infinitamente.
                  const gridCols = Math.max(2, currentColumns)
                  const availW = Math.max(160, panelWidth - 72)
                  const cellW = Math.floor((availW - (gridCols - 1) * 8) / gridCols)
                  const cellH = Math.max(150, Math.round(cellW * 0.85))
                  // Altura fixa = 2 linhas de widgets + gap entre elas + padding do grid
                  const previewH = cellH * 2 + 8 + 16

                  return (
                    <div
                      className="nscroll"
                      style={{
                        borderRadius: 8,
                        background: '#050507',
                        border: '1px solid rgba(255,255,255,0.04)',
                        height: previewH,
                        overflowY: 'auto',
                        overflowX: 'hidden',
                      }}
                    >
                      {deviceWidgets.length === 0 ? (
                        <div style={{ height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 10 }}>
                          <NexusLogo size={32} color={T.t4} />
                          <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4, letterSpacing: '0.14em' }}>NENHUM WIDGET ATIVO</span>
                          <span style={{ fontFamily: T.sans, fontSize: 12, color: T.t4 }}>Use o chat para adicionar widgets</span>
                        </div>
                      ) : (
                        <div style={{
                          padding: 8,
                          display: 'grid',
                          gridTemplateColumns: `repeat(${gridCols}, minmax(0, 1fr))`,
                          gridAutoRows: `${cellH}px`,
                          gap: 8,
                        }}>
                          {deviceWidgets.map(widget => {
                            const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small'
                            const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
                            const clampedCols = Math.min(cols, gridCols)
                            const spanStyle: React.CSSProperties = {}
                            if (widget.gridColumn !== undefined && widget.gridRow !== undefined) {
                              spanStyle.gridColumn = `${widget.gridColumn + 1} / span ${clampedCols}`
                              spanStyle.gridRow = `${widget.gridRow + 1} / span ${rows}`
                            } else {
                              if (clampedCols > 1) spanStyle.gridColumn = `span ${clampedCols}`
                              if (rows > 1) spanStyle.gridRow = `span ${rows}`
                            }
                            return (
                              <div key={widget.id} style={spanStyle}>
                                <DeviceWidget widget={widget} onEditConfig={setConfigWidget} />
                              </div>
                            )
                          })}
                        </div>
                      )}
                    </div>
                  )
                })()}
              </div>
            </div>
          ) : (
            <div
              onClick={toggleExpand}
              onMouseLeave={e => { e.currentTarget.style.borderColor = 'rgba(255,255,255,0.07)'; e.currentTarget.style.boxShadow = 'none' }}
              style={{
                background: '#070709',
                borderRadius: 10,
                padding: 6,
                border: `1px solid rgba(255,255,255,0.07)`,
                cursor: 'pointer',
                position: 'relative',
                transition: 'all 0.22s ease',
              }}
            >
              <div style={{
                position: 'absolute',
                bottom: -1, left: '50%', transform: 'translateX(-50%)',
                width: 36, height: 1,
                background: T.violet, borderRadius: 1,
                boxShadow: `0 0 10px ${T.violet}`,
                animation: 'led 3.5s ease-in-out infinite',
              }} />
              <div style={{
                borderRadius: 6, background: '#050507',
                border: '1px solid rgba(255,255,255,0.04)',
                padding: 6, minHeight: 90, maxHeight: 180, overflowY: 'auto', overflowX: 'hidden',
                transition: 'all 0.3s cubic-bezier(0.32, 0.72, 0, 1)'
              }}
                className="nscroll"
              >
                {deviceWidgets.length === 0 ? (
                  <div style={{ height: 90, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4 }}>vazio</span>
                  </div>
                ) : (
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 4 }}>
                    {deviceWidgets.map((w, i) => {
                      const accentKey = WIDGET_ACCENT[w.type] ?? 'violet2'
                      const accent = T[accentKey] as string
                      return (
                        <div key={w.id ?? i} style={{
                          background: 'rgba(255,255,255,0.025)',
                          borderRadius: 6,
                          padding: '6px 7px',
                          border: `1px solid ${accent}1a`,
                          minHeight: 48,
                          overflow: 'hidden',
                          display: 'flex',
                          flexDirection: 'column',
                          justifyContent: 'center',
                        }}>
                          <MiniWidget w={w} T={T} accent={accent} />
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>
              <div style={{ textAlign: 'center', marginTop: 5 }}>
                <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4 }}>
                  clique para expandir · {deviceWidgets.length} widget{deviceWidgets.length !== 1 ? 's' : ''}
                </span>
              </div>
            </div>
          )}

          {deviceWidgets.length > 0 && (
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 8 }}>
              <button
                onClick={clearAllWidgets}
                style={{
                  padding: '5px 12px', borderRadius: 7,
                  background: clearConfirm ? 'rgba(239,68,68,0.15)' : 'transparent',
                  border: `1px solid ${clearConfirm ? 'rgba(239,68,68,0.4)' : T.border}`,
                  color: clearConfirm ? '#f87171' : T.t4,
                  fontFamily: T.mono, fontSize: 9, cursor: 'pointer',
                  letterSpacing: '0.05em', transition: 'all 0.2s',
                }}
              >
                {clearConfirm ? 'CONFIRMAR LIMPEZA' : 'LIMPAR TUDO'}
              </button>
            </div>
          )}
        </div>

        {/* ── SKINS section ── */}
        {(() => {
          const SKINNABLE: Array<{ type: 'media_player' | 'system_monitor'; label: string }> = [
            { type: 'media_player', label: 'Media' },
            { type: 'system_monitor', label: 'Monitor' },
          ]
          const hasAnySkin = savedSkins.length > 0 || deviceWidgets.some(hasSkin)
          if (!hasAnySkin) return null

          const tabAccent = skinTab === 'media_player' ? T.green : T.cyan
          const tabAccentKey: keyof typeof T = skinTab === 'media_player' ? 'green' : 'cyan'
          const activeWidget = deviceWidgets.find(w => w.type === skinTab && hasSkin(w))
          const activeHtmlLen = activeWidget ? ((activeWidget as Record<string, unknown>)._skin_html as string)?.length ?? 0 : 0
          const matchedSkin = activeWidget
            ? savedSkins.find(s => s.widget_type === skinTab && s.html_length === activeHtmlLen)
            : null
          const tabSkins = savedSkins.filter(s => s.widget_type === skinTab)
          const isSavingTab = savingWidgetId === activeWidget?.id

          return (
            <>
              <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />
              <div style={{ padding: '12px 16px 0', flexShrink: 0 }}>

                {/* Header */}
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontFamily: T.mono, fontSize: 10, fontWeight: 600, color: T.t3, letterSpacing: '0.14em' }}>SKINS</span>
                    {savedSkins.length > 0 && (
                      <span style={{
                        fontFamily: T.mono, fontSize: 8, color: T.violet2,
                        background: `${T.violet2}18`, border: `1px solid ${T.violet2}30`,
                        borderRadius: 4, padding: '1px 5px',
                      }}>
                        {savedSkins.length}
                      </span>
                    )}
                  </div>
                  <button
                    onClick={() => setSkinsExpanded(e => !e)}
                    style={{ background: 'none', border: 'none', cursor: 'pointer', color: T.t4, padding: 2 }}
                  >
                    <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"
                      style={{ transform: skinsExpanded ? 'rotate(0deg)' : 'rotate(-90deg)', transition: 'transform 0.2s', display: 'block' }}
                    >
                      <polyline points="6 9 12 15 18 9" />
                    </svg>
                  </button>
                </div>

                {skinsExpanded && (
                  <div style={{ paddingBottom: 14 }}>

                    {/* Tab bar */}
                    <div style={{ display: 'flex', gap: 2, marginBottom: 10, background: T.s2, borderRadius: 8, padding: 3, border: `1px solid ${T.border}` }}>
                      {SKINNABLE.map(({ type, label }) => {
                        const isActive = skinTab === type
                        const tAccentKey: keyof typeof T = type === 'media_player' ? 'green' : 'cyan'
                        const tAccent = T[tAccentKey] as string
                        const hasActiveSkin = deviceWidgets.some(w => w.type === type && hasSkin(w))
                        const savedCount = savedSkins.filter(s => s.widget_type === type).length
                        return (
                          <button
                            key={type}
                            onClick={() => { setSkinTab(type); setSavingWidgetId(null) }}
                            style={{
                              flex: 1, padding: '5px 0', borderRadius: 6,
                              background: isActive ? T.s3 : 'transparent',
                              border: isActive ? `1px solid ${tAccent}33` : '1px solid transparent',
                              color: isActive ? tAccent : T.t4,
                              fontFamily: T.mono, fontSize: 9, fontWeight: isActive ? 600 : 400,
                              letterSpacing: '0.06em', cursor: 'pointer',
                              transition: 'all 0.15s',
                              display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 4,
                            }}
                          >
                            {label}
                            {(hasActiveSkin || savedCount > 0) && (
                              <span style={{
                                width: 4, height: 4, borderRadius: '50%',
                                background: isActive ? tAccent : T.t4,
                                flexShrink: 0, transition: 'background 0.15s',
                              }} />
                            )}
                            {savedCount > 0 && (
                              <span style={{
                                fontFamily: T.mono, fontSize: 7,
                                color: isActive ? tAccent : T.t4,
                                opacity: 0.8,
                              }}>
                                {savedCount}
                              </span>
                            )}
                          </button>
                        )
                      })}
                    </div>

                    {/* Active skin card */}
                    {activeWidget ? (
                      <div style={{
                        background: T.s2,
                        border: `1px solid ${tabAccent}22`,
                        borderLeft: `3px solid ${tabAccent}`,
                        borderRadius: 8, padding: '9px 10px',
                        marginBottom: 8,
                      }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 5, marginBottom: 5 }}>
                          <WidgetTypeIcon type={skinTab} color={tabAccent} />
                          <div style={{ flex: 1, minWidth: 0 }}>
                            <div style={{ fontFamily: T.sans, fontSize: 10, fontWeight: 600, color: T.t1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {activeWidget.label || skinTab}
                            </div>
                            <div style={{ fontFamily: T.mono, fontSize: 8, color: T.t4, letterSpacing: '0.04em' }}>
                              SKIN ATIVA
                            </div>
                          </div>
                          <div style={{
                            width: 6, height: 6, borderRadius: '50%',
                            background: tabAccent,
                            boxShadow: `0 0 5px ${tabAccent}`,
                            flexShrink: 0,
                          }} />
                        </div>

                        {matchedSkin ? (
                          <div style={{
                            display: 'flex', alignItems: 'center', gap: 5,
                            padding: '4px 7px', borderRadius: 6,
                            background: `${tabAccent}10`, border: `1px solid ${tabAccent}22`,
                          }}>
                            <svg width="9" height="9" viewBox="0 0 24 24" fill={tabAccent} style={{ flexShrink: 0 }}>
                              <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>
                            </svg>
                            <span style={{ fontFamily: T.sans, fontSize: 9, color: tabAccent, fontWeight: 500, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {matchedSkin.name}
                            </span>
                            <span style={{ fontFamily: T.mono, fontSize: 8, color: T.t4 }}>salva</span>
                          </div>
                        ) : isSavingTab ? (
                          <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                            <input
                              autoFocus
                              value={skinNameInput}
                              onChange={e => setSkinNameInput(e.target.value)}
                              onKeyDown={e => { if (e.key === 'Enter') handleSaveSkin(); if (e.key === 'Escape') setSavingWidgetId(null) }}
                              placeholder="Nome da skin..."
                              style={{
                                flex: 1, padding: '4px 7px',
                                background: T.s3, border: `1px solid ${T.borderV}`,
                                borderRadius: 6, color: T.t1, fontFamily: T.mono, fontSize: 9,
                                outline: 'none',
                              }}
                            />
                            <button
                              onClick={handleSaveSkin}
                              disabled={!skinNameInput.trim() || skinSaving}
                              style={{
                                padding: '4px 9px', borderRadius: 6,
                                background: `${tabAccent}20`, border: `1px solid ${tabAccent}44`,
                                color: tabAccent, fontFamily: T.mono, fontSize: 9, fontWeight: 600,
                                cursor: 'pointer', opacity: skinSaving ? 0.5 : 1, flexShrink: 0,
                              }}
                            >
                              OK
                            </button>
                            <button
                              onClick={() => setSavingWidgetId(null)}
                              style={{ background: 'none', border: 'none', color: T.t4, cursor: 'pointer', padding: '0 2px', fontSize: 12 }}
                            >
                              ✕
                            </button>
                          </div>
                        ) : (
                          <button
                            onClick={() => { setSavingWidgetId(activeWidget.id ?? null); setSkinNameInput('') }}
                            style={{
                              width: '100%', padding: '4px 0', borderRadius: 6,
                              background: 'transparent', border: `1px dashed ${T.border}`,
                              color: T.t3, fontFamily: T.mono, fontSize: 9,
                              cursor: 'pointer', transition: 'all 0.15s',
                              letterSpacing: '0.05em',
                            }}
                          >
                            + Salvar na biblioteca
                          </button>
                        )}
                      </div>
                    ) : (
                      <div style={{
                        padding: '8px 10px', borderRadius: 8,
                        background: T.s2, border: `1px dashed ${T.border}`,
                        marginBottom: 8, textAlign: 'center',
                      }}>
                        <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4 }}>
                          Sem skin ativa neste widget
                        </span>
                      </div>
                    )}

                    {/* Saved skins for this tab */}
                    {tabSkins.length > 0 && (
                      <>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 5 }}>
                          <div style={{ flex: 1, height: 1, background: T.border }} />
                          <span style={{ fontFamily: T.mono, fontSize: 8, color: T.t4, letterSpacing: '0.08em' }}>
                            BIBLIOTECA
                          </span>
                          <div style={{ flex: 1, height: 1, background: T.border }} />
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                          {tabSkins.map((skin, idx) => {
                            const compatible = deviceWidgets.some(w => w.type === skin.widget_type)
                            const isCurrentSkin = skin.id === matchedSkin?.id
                            return (
                              <div
                                key={skin.id}
                                style={{
                                  background: isCurrentSkin ? `${tabAccent}08` : T.s2,
                                  border: `1px solid ${isCurrentSkin ? `${tabAccent}30` : T.border}`,
                                  borderLeft: `3px solid ${isCurrentSkin ? tabAccent : T.border}`,
                                  borderRadius: 8,
                                  padding: '8px 10px',
                                  display: 'flex', alignItems: 'center', gap: 7,
                                  transition: 'all 0.15s',
                                }}
                              >
                                {/* Index */}
                                <span style={{
                                  fontFamily: T.mono, fontSize: 8, color: isCurrentSkin ? tabAccent : T.t4,
                                  width: 12, flexShrink: 0, textAlign: 'right',
                                }}>
                                  {String(idx + 1).padStart(2, '0')}
                                </span>

                                {/* Name + type */}
                                <div style={{ flex: 1, minWidth: 0 }}>
                                  <div style={{
                                    fontFamily: T.sans, fontSize: 11, fontWeight: 600,
                                    color: isCurrentSkin ? tabAccent : T.t1,
                                    overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                                  }}>
                                    {skin.name}
                                  </div>
                                  <div style={{ fontFamily: T.mono, fontSize: 8, color: T.t4, marginTop: 1, letterSpacing: '0.04em' }}>
                                    {skin.widget_type === 'media_player' ? 'Media Player' : 'System Monitor'}
                                  </div>
                                </div>

                                {/* Apply */}
                                <button
                                  onClick={() => handleApplySkin(skin.id, skin.widget_type)}
                                  disabled={!compatible}
                                  title={compatible ? 'Aplicar' : 'Nenhum widget compatível no layout'}
                                  style={{
                                    width: 26, height: 26, borderRadius: 7,
                                    background: compatible ? `${tabAccent}18` : 'transparent',
                                    border: `1px solid ${compatible ? `${tabAccent}40` : T.border}`,
                                    color: compatible ? tabAccent : T.t4,
                                    cursor: compatible ? 'pointer' : 'not-allowed',
                                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                                    flexShrink: 0, transition: 'all 0.15s',
                                  }}
                                >
                                  <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                                    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
                                  </svg>
                                </button>

                                {/* Delete */}
                                <button
                                  onClick={() => handleDeleteSkin(skin.id)}
                                  title="Remover da biblioteca"
                                  style={{
                                    width: 22, height: 22, borderRadius: 6,
                                    background: 'transparent', border: `1px solid transparent`,
                                    color: T.t4, cursor: 'pointer',
                                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                                    flexShrink: 0, transition: 'all 0.15s',
                                    fontSize: 13,
                                  }}
                                >
                                  ✕
                                </button>
                              </div>
                            )
                          })}
                        </div>
                      </>
                    )}

                    {tabSkins.length === 0 && !activeWidget && (
                      <div style={{ textAlign: 'center', paddingTop: 4 }}>
                        <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4 }}>
                          Nenhuma skin salva para este plugin
                        </span>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </>
          )
        })()}

        {/* Divider */}
        <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />

        {/* Pending approvals */}
        {pendingActions.length > 0 && (
          <div style={{ padding: '12px 16px', flexShrink: 0 }}>
            <div style={{ fontFamily: T.mono, fontSize: 10, fontWeight: 600, color: T.t3, letterSpacing: '0.18em', marginBottom: 8 }}>
              AGUARDANDO APROVAÇÃO
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              {pendingActions.map(p => {
                if (p.isDynamic) {
                  return (
                    <div key={p.id} style={{
                      background: T.s2,
                      border: `1px solid rgba(139,92,246,0.2)`,
                      borderRadius: 10,
                      padding: '10px 12px',
                      boxShadow: T.shadow,
                    }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 6 }}>
                        <span style={{ width: 5, height: 5, borderRadius: '50%', background: T.violet2, flexShrink: 0, animation: 'pulseA 1.5s infinite' }} />
                        <span style={{ fontFamily: T.sans, fontSize: 11, color: T.t2, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {p.actionName}
                        </span>
                      </div>
                      <div style={{ fontFamily: T.mono, fontSize: 9, color: T.t4, marginBottom: 8 }}>Requer revisão de código</div>
                      <div style={{ display: 'flex', gap: 5 }}>
                        <button
                          onClick={() => setModalActionId(p.id)}
                          style={{
                            flex: 1, padding: '6px', borderRadius: 7,
                            background: 'rgba(139,92,246,0.15)', border: '1px solid rgba(139,92,246,0.3)',
                            color: '#a78bfa', fontFamily: T.sans, fontSize: 11, fontWeight: 600,
                            cursor: 'pointer',
                          }}
                        >
                          Ver código →
                        </button>
                        <button
                          onClick={() => handleApprove(p.id, false)}
                          style={{
                            padding: '6px 10px', borderRadius: 7,
                            background: 'transparent', border: `1px solid ${T.border}`,
                            color: T.t3, fontFamily: T.sans, fontSize: 11,
                            cursor: 'pointer',
                          }}
                        >
                          ✕
                        </button>
                      </div>
                    </div>
                  )
                }
                return (
                  <div key={p.id} style={{
                    background: T.s2,
                    border: `1px solid rgba(224,144,64,0.2)`,
                    borderRadius: 10,
                    padding: '10px 12px',
                    boxShadow: T.shadow,
                  }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 8 }}>
                      <span style={{ width: 5, height: 5, borderRadius: '50%', background: T.amber, flexShrink: 0, animation: 'pulseA 1.5s infinite' }} />
                      <span style={{ fontFamily: T.sans, fontSize: 11, color: T.t2, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {p.actionName}
                      </span>
                    </div>
                    <div style={{ display: 'flex', gap: 5 }}>
                      <button
                        onClick={() => handleApprove(p.id, true)}
                        style={{
                          flex: 1, padding: '6px', borderRadius: 7,
                          background: T.greenG, border: `1px solid ${T.green}33`,
                          color: T.green, fontFamily: T.sans, fontSize: 11, fontWeight: 600,
                          cursor: 'pointer',
                        }}
                      >
                        ✓ Aprovar
                      </button>
                      <button
                        onClick={() => handleApprove(p.id, false)}
                        style={{
                          padding: '6px 10px', borderRadius: 7,
                          background: 'transparent', border: `1px solid ${T.border}`,
                          color: T.t3, fontFamily: T.sans, fontSize: 11,
                          cursor: 'pointer',
                        }}
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {pendingActions.length > 0 && (
          <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />
        )}

        {/* STATUS section */}
        <div style={{ padding: '12px 16px', flexShrink: 0 }}>
          <div style={{ fontFamily: T.mono, fontSize: 11, fontWeight: 600, color: T.t3, letterSpacing: '0.14em', marginBottom: 10 }}>STATUS</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 7 }}>
            <div style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 10, padding: 12, gridColumn: 'span 2', position: 'relative' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div>
                  <div style={{ fontFamily: T.mono, fontSize: 9, fontWeight: 600, color: T.t3, letterSpacing: '0.08em', marginBottom: 5 }}>LLM - Modelo</div>
                  <button
                    onClick={() => setModelPickerOpen(o => !o)}
                    disabled={modelSwitching}
                    style={{
                      background: 'none', border: 'none', padding: 0, cursor: modelSwitching ? 'wait' : 'pointer',
                      display: 'flex', alignItems: 'center', gap: 5,
                    }}
                  >
                    <span style={{ fontFamily: T.sans, fontSize: 13, fontWeight: 600, color: modelSwitching ? T.t3 : T.t1 }}>
                      {modelSwitching ? 'Trocando...' : (currentModel?.label ?? '—')}
                    </span>
                    <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                      <path d={modelPickerOpen ? 'M2 7l3-4 3 4' : 'M2 3l3 4 3-4'} stroke={T.t3} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </button>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                  <span style={{ width: 5, height: 5, borderRadius: '50%', background: connected ? T.green : T.rose, boxShadow: `0 0 6px ${connected ? T.green : T.rose}` }} />
                  <span style={{ fontFamily: T.mono, fontSize: 10, color: connected ? T.green : T.rose }}>
                    {connected ? 'ATIVO' : 'OFFLINE'}
                  </span>
                </div>
              </div>
              {modelPickerOpen && (
                <div style={{
                  position: 'absolute', left: 0, right: 0, top: '100%', marginTop: 4,
                  background: T.s1, border: `1px solid ${T.border}`, borderRadius: 8,
                  zIndex: 100, overflow: 'hidden', boxShadow: '0 8px 24px rgba(0,0,0,0.4)',
                }}>
                  {availableModels.map(m => (
                    <button
                      key={m.id}
                      onClick={() => switchModel(m.id)}
                      style={{
                        display: 'flex', alignItems: 'center', gap: 8,
                        width: '100%', padding: '9px 14px', background: 'none', border: 'none',
                        cursor: 'pointer', textAlign: 'left',
                        borderBottom: `1px solid ${T.border}`,
                      }}
                      onMouseEnter={e => (e.currentTarget.style.background = T.s2)}
                      onMouseLeave={e => (e.currentTarget.style.background = 'none')}
                    >
                      {currentModel?.id === m.id && (
                        <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                          <path d="M2 5l2.5 2.5L8 3" stroke={T.violet2} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      )}
                      {currentModel?.id !== m.id && <span style={{ width: 10 }} />}
                      <span style={{ fontFamily: T.sans, fontSize: 12, color: currentModel?.id === m.id ? T.violet2 : T.t2, fontWeight: currentModel?.id === m.id ? 600 : 400 }}>
                        {m.label}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>



          </div>
        </div>

        <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />

        {/* PLUGINS ATIVOS */}
        <div style={{ padding: '12px 16px', flexShrink: 0 }}>
          <div style={{ fontFamily: T.mono, fontSize: 11, fontWeight: 600, color: T.t3, letterSpacing: '0.14em', marginBottom: 8 }}>PLUGINS ATIVOS</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {PLUGIN_LIST.map(p => <PluginItem key={p.name} plugin={p} />)}
          </div>
        </div>

        <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />

        {/* HISTÓRICO */}
        <div style={{ padding: '12px 16px 20px', flexShrink: 0 }}>
          <div style={{ fontFamily: T.mono, fontSize: 11, fontWeight: 600, color: T.t3, letterSpacing: '0.14em', marginBottom: 8 }}>HISTÓRICO</div>
          {log.length === 0 ? (
            <div style={{ fontFamily: T.mono, fontSize: 11, fontWeight: 500, color: T.t4 }}>Nenhuma ação registrada</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              {log.map((l, i) => (
                <div key={i} style={{
                  display: 'flex', alignItems: 'center', gap: 8,
                  padding: '6px 0',
                  borderBottom: `1px solid ${T.border}`,
                }}>
                  <span style={{ width: 4, height: 4, borderRadius: '50%', background: l.accent, flexShrink: 0 }} />
                  <span style={{ fontFamily: T.sans, fontSize: 11, color: T.t3, flex: 1, lineHeight: 1.3 }}>{l.text}</span>
                  <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4, flexShrink: 0 }}>{l.time}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* DynamicPluginReviewModal — for ai_dynamic pending actions */}
      {activeModalAction?.isDynamic && (
        <DynamicPluginReviewModal
          action={activeModalAction}
          onApprove={() => { handleApprove(activeModalAction.id, true); setModalActionId(null) }}
          onReject={() => { handleApprove(activeModalAction.id, false); setModalActionId(null) }}
          onRegenerate={(fb) => { onRegenerate(fb); setModalActionId(null) }}
        />
      )}

      {/* HtmlConfigModal — for HTML widget config editing */}
      {configWidget && (
        <HtmlConfigModal
          widget={configWidget}
          onSave={updateWidgetConfig}
          onClose={() => setConfigWidget(null)}
        />
      )}
    </div>
  )
}
