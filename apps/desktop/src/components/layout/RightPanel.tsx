import React, { useState, useEffect, useRef, useCallback } from 'react'
import type { WidgetType, HtmlWidget } from 'shared-types'
import { DeviceMiniature } from '../widgets/DeviceMiniature'
import { DynamicPluginReviewModal } from '../widgets/DynamicPluginReviewModal'
import { HtmlConfigModal } from '../widgets/HtmlConfigModal'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import type { PendingWidget, WidgetData } from '../../types/desktop'
import type { Theme } from '../../themes'
import { SERVER_URL } from '../../config'
import { widgetRect } from '../../utils/gridPreview'
import {
  getSkinSavePresentation,
  shouldShowSkinSaveFeedback,
  type SavedSkinMeta,
  type SkinSaveFeedbackKind,
} from '../../utils/skinSaveState'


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
  clearAllWidgets: () => Promise<void>
  clearConfirm: boolean
  connected: boolean
  onRegenerate: (feedback: string) => void
  updateWidgetConfig: (widgetId: string, config: Record<string, string | number | boolean>) => Promise<void>
  showPreviewGrid: boolean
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
  onRegenerate,
  updateWidgetConfig,
  showPreviewGrid,
}: RightPanelProps) {
  const { T } = useTheme()
  const now = useNow()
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
  const [savingWidgetId, setSavingWidgetId] = useState<string | null>(null)
  const [skinNameInput, setSkinNameInput] = useState('')
  const [skinSaving, setSkinSaving] = useState(false)
  const [savedSkinsByWidgetId, setSavedSkinsByWidgetId] = useState<Record<string, SavedSkinMeta>>({})
  const [skinSaveFeedback, setSkinSaveFeedback] = useState<{
    widgetId: string
    kind: SkinSaveFeedbackKind
    message: string
  } | null>(null)
  const checkedSkinHtmlRef = useRef<Record<string, string>>({})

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

  useEffect(() => { refreshHistoryCount() }, [refreshHistoryCount, deviceWidgets])

  const hasSkin = (w: WidgetData) => !!(w as unknown as Record<string, unknown>)._skin_html

  useEffect(() => {
    const activeWidgetIds = new Set<string>()

    for (const widget of deviceWidgets) {
      const widgetId = widget.id
      const html = (widget as unknown as { _skin_html?: string })._skin_html
      if (!widgetId || !html) continue
      activeWidgetIds.add(widgetId)

      if (checkedSkinHtmlRef.current[widgetId] === html) continue
      checkedSkinHtmlRef.current[widgetId] = html
      setSavedSkinsByWidgetId(previous => {
        if (!previous[widgetId]) return previous
        const next = { ...previous }
        delete next[widgetId]
        return next
      })
      setSkinSaveFeedback(previous => previous?.widgetId === widgetId ? null : previous)

      fetch(`${SERVER_URL}/api/skins/status/${encodeURIComponent(widgetId)}`)
        .then(response => response.json())
        .then(data => {
          if (checkedSkinHtmlRef.current[widgetId] !== html) return
          setSavedSkinsByWidgetId(previous => {
            if (data.status === 'ok' && data.saved && data.skin) {
              return { ...previous, [widgetId]: data.skin as SavedSkinMeta }
            }
            if (!previous[widgetId]) return previous
            const next = { ...previous }
            delete next[widgetId]
            return next
          })
        })
        .catch(error => {
          console.warn(`[RightPanel] Não foi possível consultar a skin do widget ${widgetId}.`, error)
        })
    }

    for (const widgetId of Object.keys(checkedSkinHtmlRef.current)) {
      if (!activeWidgetIds.has(widgetId)) delete checkedSkinHtmlRef.current[widgetId]
    }
    setSavedSkinsByWidgetId(previous => {
      const staleIds = Object.keys(previous).filter(widgetId => !activeWidgetIds.has(widgetId))
      if (staleIds.length === 0) return previous
      const next = { ...previous }
      for (const widgetId of staleIds) delete next[widgetId]
      return next
    })
  }, [deviceWidgets])

  const handleSaveSkin = async () => {
    if (!savingWidgetId || !skinNameInput.trim()) return
    const widgetId = savingWidgetId
    setSkinSaving(true)
    setSkinSaveFeedback(null)
    try {
      const response = await fetch(`${SERVER_URL}/api/skins`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ widget_id: widgetId, name: skinNameInput.trim() }),
      })
      const data = await response.json()
      if (!response.ok || data.status === 'error' || !data.skin) {
        throw new Error(data.message || 'Não foi possível salvar a skin.')
      }
      setSavedSkinsByWidgetId(previous => ({
        ...previous,
        [widgetId]: data.skin as SavedSkinMeta,
      }))
      setSkinSaveFeedback({
        widgetId,
        kind: data.status === 'duplicate' ? 'info' : 'success',
        message: data.message || (data.status === 'duplicate'
          ? `Esta skin já estava salva como "${data.skin.name}".`
          : `Skin "${data.skin.name}" adicionada à biblioteca.`),
      })
      setSavingWidgetId(null)
      setSkinNameInput('')
    } catch (error) {
      setSkinSaveFeedback({
        widgetId,
        kind: 'error',
        message: error instanceof Error ? error.message : 'Não foi possível salvar a skin.',
      })
    } finally {
      setSkinSaving(false)
    }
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
  }, [undoLoading, historyCount, now, T.rose, T.violet2])

  const handleRedo = useCallback(async () => {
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
  }, [redoLoading, redoCount, now, T.green, T.rose])

  const handleDragStart = (e: React.MouseEvent) => {
    isDragging.current = true
    setDragging(true)
    dragStartX.current = e.clientX
    dragStartWidth.current = panelWidth
    e.preventDefault()
  }

  const handleApprove = async (id: string, approved: boolean) => {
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
  }

  const toggleExpand = () => {
    setPanelWidth(isExpanded ? MIN_WIDTH : MAX_WIDTH)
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
            <span style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, letterSpacing: '0.14em' }}>DISPOSITIVO</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <button
                onClick={toggleExpand}
                title={isExpanded ? 'Recolher' : 'Expandir layout'}
                style={{
                  width: 28, height: 28, borderRadius: 8,
                  background: T.s3,
                  border: `1px solid ${isExpanded ? T.borderV : T.border}`,
                  color: isExpanded ? T.violet2 : T.t3,
                  cursor: 'pointer',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  transition: 'all 0.2s',
                }}
              >
                <svg
                  width="14" height="14" viewBox="0 0 24 24"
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
                background: '#111116',
                borderRadius: 10,
                padding: 8,
                border: '1px solid rgba(255,255,255,0.18)',
                position: 'relative',
                boxShadow: '0 10px 36px rgba(0,0,0,0.5), inset 0 1px 0 rgba(255,255,255,0.08)',
              }}>
                <div style={{
                  position: 'absolute',
                  bottom: -1, left: '50%', transform: 'translateX(-50%)',
                  width: 50, height: 1.5,
                  background: T.violet, borderRadius: 1,
                  boxShadow: `0 0 20px ${T.violet}`,
                  animation: 'led 3.5s ease-in-out infinite',
                }} />
                {/* Miniatura proporcional do palco 800×450 (DeviceMiniature) —
                    os espelhos renderizam nos px reais do device e o scale
                    reduz tudo; 4 linhas sempre visíveis, sem scroll. */}
                {deviceWidgets.length === 0 ? (
                  <div style={{
                    borderRadius: 12,
                    background: '#09090d',
                    border: '1px solid rgba(255,255,255,0.1)',
                    aspectRatio: '800 / 450',
                    display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 10,
                  }}>
                    <NexusLogo size={32} color={T.t4} />
                    <span style={{ fontFamily: T.sans, fontSize: 'calc(9px * var(--ui-scale, 1))', color: T.t4, letterSpacing: '0.14em' }}>NENHUM WIDGET ATIVO</span>
                    <span style={{ fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t4 }}>Use o chat para adicionar widgets</span>
                  </div>
                ) : (
                  <DeviceMiniature
                    widgets={deviceWidgets}
                    columns={currentColumns}
                    uiScale={uiScale}
                    onEditConfig={setConfigWidget}
                  />
                )}
              </div>
            </div>
          ) : (
            <div
              onClick={toggleExpand}
              onKeyDown={event => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  toggleExpand()
                }
              }}
              onMouseEnter={e => {
                e.currentTarget.style.borderColor = T.borderV
                e.currentTarget.style.boxShadow = `0 8px 24px ${T.violetG}`
              }}
              onMouseLeave={e => { e.currentTarget.style.borderColor = 'rgba(255,255,255,0.18)'; e.currentTarget.style.boxShadow = 'none' }}
              role="button"
              tabIndex={0}
              aria-label="Expandir visualização do dispositivo"
              title="Expandir visualização do dispositivo"
              style={{
                background: '#111116',
                borderRadius: 10,
                padding: 6,
                border: `1px solid rgba(255,255,255,0.18)`,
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
                borderRadius: 6, background: '#09090d',
                border: '1px solid rgba(255,255,255,0.1)',
                padding: 6, minHeight: 90, maxHeight: 180, overflowY: 'auto', overflowX: 'hidden',
                transition: 'all 0.3s cubic-bezier(0.32, 0.72, 0, 1)'
              }}
                className="nscroll"
              >
                {deviceWidgets.length === 0 ? (
                  <div style={{ height: 90, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <span style={{ fontFamily: T.sans, fontSize: 'calc(9px * var(--ui-scale, 1))', color: T.t4 }}>vazio</span>
                  </div>
                ) : (() => {
                  // Minimapa abstrato: mesma lógica espacial do GridPreviewVisual do chat
                  // (widgetRect + colunas reais do device) — cada bloco na posição/tamanho
                  // REAIS do widget, não um dump em 2 colunas fixas.
                  const cols = Math.max(2, currentColumns)
                  const rects = deviceWidgets.map(widgetRect)
                  const CELL = 32
                  return (
                    <div style={{
                      display: 'grid',
                      gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
                      gridAutoRows: `${CELL}px`,
                      gap: 4,
                      padding: 3,
                      borderRadius: 5,
                      backgroundImage: showPreviewGrid ? `linear-gradient(to right, rgba(255,255,255,0.1) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.1) 1px, transparent 1px)` : undefined,
                      backgroundSize: showPreviewGrid ? `calc(100% / ${cols}) ${CELL + 4}px` : undefined,
                      backgroundPosition: showPreviewGrid ? '3px 3px' : undefined,
                    }}>
                      {deviceWidgets.map((w, i) => {
                        const accentKey = WIDGET_ACCENT[w.type] ?? 'violet2'
                        const accent = T[accentKey] as string
                        const r = rects[i]
                        return (
                          <div key={w.id ?? i} style={{
                            gridColumn: `${r.x + 1} / span ${Math.min(r.w, cols)}`,
                            gridRow: `${r.y + 1} / span ${r.h}`,
                            background: `${accent}18`,
                            border: `1px solid ${accent}30`,
                            borderRadius: 6,
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            overflow: 'hidden',
                          }}>
                            <WidgetTypeIcon type={w.type} color={accent} />
                          </div>
                        )
                      })}
                    </div>
                  )
                })()}
              </div>
              <div style={{
                display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 7,
                marginTop: 8, paddingTop: 8, borderTop: '1px solid rgba(255,255,255,0.12)',
                color: T.t2, fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 600,
              }}>
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M15 3h6v6M21 3l-7 7M9 21H3v-6M3 21l7-7" />
                </svg>
                Ver dispositivo em tamanho completo
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M9 18l6-6-6-6" />
                </svg>
              </div>
            </div>
          )}

          {(historyCount > 0 || redoCount > 0) && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginTop: 10 }}>
              <button
                onClick={handleUndo}
                disabled={historyCount === 0 || undoLoading}
                title={historyCount > 0 ? `Desfazer (${historyCount} passo${historyCount !== 1 ? 's' : ''} disponível${historyCount !== 1 ? 'is' : ''})` : 'Sem histórico para desfazer'}
                style={{
                  minHeight: 40, padding: '8px 10px', borderRadius: 9,
                  background: historyCount > 0 ? T.s3 : T.s2,
                  border: `1px solid ${T.border}`,
                  color: historyCount > 0 ? T.t1 : T.t3,
                  cursor: historyCount > 0 ? 'pointer' : 'not-allowed',
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 7,
                  fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600,
                  transition: 'all 0.2s', opacity: undoLoading ? 0.5 : 1,
                }}
              >
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="m9 14-5-5 5-5" />
                  <path d="M20 20v-7a4 4 0 00-4-4H4" />
                </svg>
                Desfazer
              </button>
              <button
                onClick={handleRedo}
                disabled={redoCount === 0 || redoLoading}
                title={redoCount > 0 ? `Refazer (${redoCount} passo${redoCount !== 1 ? 's' : ''} disponível${redoCount !== 1 ? 'is' : ''})` : 'Sem operação para refazer'}
                style={{
                  minHeight: 40, padding: '8px 10px', borderRadius: 9,
                  background: redoCount > 0 ? T.s3 : T.s2,
                  border: `1px solid ${T.border}`,
                  color: redoCount > 0 ? T.t1 : T.t3,
                  cursor: redoCount > 0 ? 'pointer' : 'not-allowed',
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 7,
                  fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600,
                  transition: 'all 0.2s', opacity: redoLoading ? 0.5 : 1,
                }}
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
            <div style={{ display: 'flex', marginTop: 10 }}>
              <button
                onClick={clearAllWidgets}
                style={{
                  width: '100%', padding: '10px 14px', borderRadius: 9,
                  background: clearConfirm ? 'rgba(239,68,68,0.16)' : 'rgba(239,68,68,0.05)',
                  border: `1px solid ${clearConfirm ? 'rgba(239,68,68,0.48)' : 'rgba(239,68,68,0.2)'}`,
                  color: clearConfirm ? '#fecaca' : T.t2,
                  fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600, cursor: 'pointer',
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
                  transition: 'all 0.2s',
                }}
              >
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M3 6h18" />
                  <path d="M8 6V4h8v2M19 6l-1 14H6L5 6" />
                </svg>
                {clearConfirm ? 'Confirmar limpeza' : 'Limpar todos os widgets'}
              </button>
            </div>
          )}
        </div>

        {/* ── SALVAR SKIN — salva a skin ativa de um widget na biblioteca ── */}
        {(() => {
          const skinned = deviceWidgets.filter(hasSkin)
          if (skinned.length === 0) return null

          return (
            <>
              <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />
              <div style={{ padding: '12px 16px 0', flexShrink: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10 }}>
                  <span style={{ fontFamily: T.sans, fontSize: 'calc(10px * var(--ui-scale, 1))', fontWeight: 600, color: T.t3, letterSpacing: '0.14em' }}>SALVAR SKIN</span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {skinned.map(w => {
                    const accent = w.type === 'media_player' ? T.green : w.type === 'button_grid' ? T.amber : T.cyan
                    const savedSkin = w.id ? savedSkinsByWidgetId[w.id] ?? null : null
                    const isSaving = savingWidgetId === w.id && !savedSkin
                    const savePresentation = getSkinSavePresentation(savedSkin, skinSaving && isSaving)
                    const feedback = skinSaveFeedback?.widgetId === w.id ? skinSaveFeedback : null
                    return (
                      <div key={w.id} style={{
                        background: T.s2,
                        border: `1px solid ${accent}22`,
                        borderLeft: `3px solid ${accent}`,
                        borderRadius: 8, padding: '9px 10px',
                      }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 5, marginBottom: 6 }}>
                          <WidgetTypeIcon type={w.type} color={accent} />
                          <div style={{ flex: 1, minWidth: 0 }}>
                            <div style={{ fontFamily: T.sans, fontSize: 'calc(10px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {w.label || w.type}
                            </div>
                            <div style={{ fontFamily: T.sans, fontSize: 'calc(8px * var(--ui-scale, 1))', color: T.t4, letterSpacing: '0.04em' }}>SKIN ATIVA</div>
                          </div>
                          <div style={{ width: 6, height: 6, borderRadius: '50%', background: accent, boxShadow: `0 0 5px ${accent}`, flexShrink: 0 }} />
                        </div>

                        {isSaving ? (
                          <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                            <input
                              autoFocus
                              value={skinNameInput}
                              onChange={e => setSkinNameInput(e.target.value)}
                              onKeyDown={e => { if (e.key === 'Enter') handleSaveSkin(); if (e.key === 'Escape') setSavingWidgetId(null) }}
                              placeholder="Nome da skin..."
                              style={{ flex: 1, padding: '4px 7px', background: T.s3, border: `1px solid ${T.borderV}`, borderRadius: 6, color: T.t1, fontFamily: T.sans, fontSize: 'calc(9px * var(--ui-scale, 1))', outline: 'none' }}
                            />
                            <button
                              onClick={handleSaveSkin}
                              disabled={!skinNameInput.trim() || skinSaving}
                              style={{ padding: '4px 9px', borderRadius: 6, background: `${accent}20`, border: `1px solid ${accent}44`, color: accent, fontFamily: T.sans, fontSize: 'calc(9px * var(--ui-scale, 1))', fontWeight: 600, cursor: 'pointer', opacity: skinSaving ? 0.5 : 1, flexShrink: 0 }}
                            >
                              OK
                            </button>
                            <button
                              onClick={() => setSavingWidgetId(null)}
                              style={{ background: 'none', border: 'none', color: T.t4, cursor: 'pointer', padding: '0 2px', fontSize: 'calc(12px * var(--ui-scale, 1))' }}
                            >
                              ✕
                            </button>
                          </div>
                        ) : (
                          <button
                            onClick={() => {
                              if (savePresentation.disabled) return
                              setSavingWidgetId(w.id ?? null)
                              setSkinNameInput('')
                              setSkinSaveFeedback(null)
                            }}
                            disabled={savePresentation.disabled}
                            title={savedSkin ? `Esta skin já está salva como "${savedSkin.name}"` : 'Salvar esta skin na biblioteca'}
                            style={{
                              width: '100%', padding: '4px 7px', borderRadius: 6,
                              background: savedSkin ? `${accent}12` : 'transparent',
                              border: `1px ${savedSkin ? 'solid' : 'dashed'} ${savedSkin ? `${accent}44` : T.border}`,
                              color: savedSkin ? accent : T.t3,
                              fontFamily: T.sans, fontSize: 'calc(9px * var(--ui-scale, 1))',
                              cursor: savePresentation.disabled ? 'not-allowed' : 'pointer',
                              letterSpacing: '0.03em', opacity: savePresentation.disabled && !savedSkin ? 0.5 : 1,
                              overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                            }}
                          >
                            {savePresentation.label}
                          </button>
                        )}

                        {feedback && shouldShowSkinSaveFeedback(feedback.kind) && (
                          <div
                            role="status"
                            style={{
                              marginTop: 6, padding: '5px 7px', borderRadius: 6,
                              background: feedback.kind === 'error' ? 'rgba(239,68,68,0.1)' : `${accent}10`,
                              border: `1px solid ${feedback.kind === 'error' ? 'rgba(239,68,68,0.25)' : `${accent}28`}`,
                              color: feedback.kind === 'error' ? '#f87171' : accent,
                              fontFamily: T.sans, fontSize: 'calc(8px * var(--ui-scale, 1))', lineHeight: 1.4,
                            }}
                          >
                            {feedback.kind === 'error' ? '⚠ ' : '✓ '}{feedback.message}
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>

                <div style={{ marginTop: 8, fontFamily: T.sans, fontSize: 'calc(8px * var(--ui-scale, 1))', color: T.t4, letterSpacing: '0.04em' }}>
                  Gerencie e aplique skins na aba <span style={{ color: T.t3 }}>Skins</span>.
                </div>
              </div>
            </>
          )
        })()}

        {/* Divider */}
        <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />

        {/* Dynamic widgets need a code review; ordinary approvals stay in the chat. */}
        {pendingActions.some(action => action.isDynamic) && (
          <div style={{ padding: '12px 16px', flexShrink: 0 }}>
            <div style={{ fontFamily: T.sans, fontSize: 'calc(10px * var(--ui-scale, 1))', fontWeight: 600, color: T.t3, letterSpacing: '0.18em', marginBottom: 8 }}>
              REVISÃO DE CÓDIGO
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              {pendingActions.filter(action => action.isDynamic).map(p => (
                <div key={p.id} style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 10, padding: '10px 12px', boxShadow: T.shadow }}>
                  <div style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2, marginBottom: 6, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {p.actionName}
                  </div>
                  <button
                    onClick={() => setModalActionId(p.id)}
                    style={{ width: '100%', padding: '7px', borderRadius: 7, background: T.s3, border: `1px solid ${T.border}`, color: T.t1, fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 600, cursor: 'pointer' }}
                  >
                    Revisar código
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {pendingActions.some(action => action.isDynamic) && (
          <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />
        )}

        {/* STATUS section */}
        <div style={{ padding: '12px 16px', flexShrink: 0 }}>
          <div style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 600, color: T.t3, letterSpacing: '0.08em', marginBottom: 10 }}>VISÃO GERAL</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 7 }}>
            <div style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 10, padding: 10 }}>
              <div style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2, marginBottom: 5 }}>Dispositivo</div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: connected ? T.green : T.rose, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600 }}>
                <span style={{ width: 7, height: 7, borderRadius: '50%', background: 'currentColor', boxShadow: `0 0 6px ${connected ? T.green : T.rose}` }} />
                {connected ? 'Conectado' : 'Offline'}
              </div>
            </div>
            <div style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 10, padding: 10 }}>
              <div style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2, marginBottom: 5 }}>No layout</div>
              <div style={{ fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1 }}>
                {deviceWidgets.length} widget{deviceWidgets.length === 1 ? '' : 's'}
              </div>
            </div>
          </div>
        </div>



        <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />

        {/* HISTÓRICO */}
        <div style={{ padding: '12px 16px 20px', flexShrink: 0 }}>
          <div style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 600, color: T.t3, letterSpacing: '0.14em', marginBottom: 8 }}>HISTÓRICO</div>
          {log.length === 0 ? (
            <div style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 500, color: T.t4 }}>Nenhuma ação registrada</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              {log.map((l, i) => (
                <div key={i} style={{
                  display: 'flex', alignItems: 'center', gap: 8,
                  padding: '6px 0',
                  borderBottom: `1px solid ${T.border}`,
                }}>
                  <span style={{ width: 4, height: 4, borderRadius: '50%', background: l.accent, flexShrink: 0 }} />
                  <span style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, flex: 1, lineHeight: 1.3 }}>{l.text}</span>
                  <span style={{ fontFamily: T.sans, fontSize: 'calc(9px * var(--ui-scale, 1))', color: T.t4, flexShrink: 0 }}>{l.time}</span>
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
