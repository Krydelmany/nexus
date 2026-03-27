import React, { useState, useEffect, useRef } from 'react'
import type { WidgetType, WidgetSize } from 'shared-types'
import { DeviceWidget } from '../widgets/DeviceWidget'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import type { PendingWidget, WidgetData } from '../../types/desktop'
import type { Theme } from '../../themes'

const DEFAULT_WIDGET_SIZE: Record<WidgetType, WidgetSize> = {
  button: 'small', stat: 'small', timer: 'small',
  text: 'small', slider: 'medium', media_player: 'medium',
}
const WIDGET_SIZE_DIMENSIONS: Record<WidgetSize, { cols: number; rows: number }> = {
  small: { cols: 1, rows: 1 },
  medium: { cols: 2, rows: 1 },
  tall: { cols: 1, rows: 2 },
  large: { cols: 2, rows: 2 },
}

const WIDGET_ACCENT: Partial<Record<WidgetType, keyof Theme>> = {
  timer: 'amber',
  stat: 'cyan',
  media_player: 'green',
  text: 'violet2',
  slider: 'green',
  button: 'violet2',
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

// ── RightPanel ────────────────────────────────────────────────
type RightPanelProps = {
  pendingActions: PendingWidget[]
  approveAction: (id: string, approved: boolean) => Promise<void>
  deviceWidgets: WidgetData[]
  clearAllWidgets: () => Promise<void>
  clearConfirm: boolean
  connected: boolean
}

const MIN_WIDTH = 290
const MAX_WIDTH = 640
const EXPANDED_WIDTH = 520

export function RightPanel({
  pendingActions,
  approveAction,
  deviceWidgets,
  clearAllWidgets,
  clearConfirm,
  connected,
}: RightPanelProps) {
  const { T } = useTheme()
  const now = useNow()
  const [panelWidth, setPanelWidth] = useState(MIN_WIDTH)
  const [dragging, setDragging] = useState(false)
  const [log, setLog] = useState<LogEntry[]>([])
  const [handleHovered, setHandleHovered] = useState(false)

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

          {/* Device preview: compact chips when collapsed, full widget grid when expanded */}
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
                <div style={{
                  borderRadius: 8,
                  background: '#050507',
                  border: '1px solid rgba(255,255,255,0.04)',
                  padding: 10,
                  height: 320,
                  overflowY: 'auto',
                  overflowX: 'hidden',
                }}
                  className="nscroll"
                >
                  {deviceWidgets.length === 0 ? (
                    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 10 }}>
                      <NexusLogo size={32} color={T.t4} />
                      <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4, letterSpacing: '0.14em' }}>NENHUM WIDGET ATIVO</span>
                      <span style={{ fontFamily: T.sans, fontSize: 12, color: T.t4 }}>Use o chat para adicionar widgets</span>
                    </div>
                  ) : (
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 8 }}>
                      {deviceWidgets.map(widget => {
                        const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small'
                        const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
                        const spanStyle: React.CSSProperties = {}
                        if (widget.gridColumn !== undefined && widget.gridRow !== undefined) {
                          spanStyle.gridColumn = `${widget.gridColumn + 1} / span ${cols}`
                          spanStyle.gridRow = `${widget.gridRow + 1} / span ${rows}`
                        } else {
                          if (cols > 1) spanStyle.gridColumn = `span ${cols}`
                          if (rows > 1) spanStyle.gridRow = `span ${rows}`
                        }
                        return (
                          <div key={widget.id} style={spanStyle}>
                            <DeviceWidget widget={widget} />
                          </div>
                        )
                      })}
                    </div>
                  )}
                </div>
              </div>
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
          ) : (
            <div
              onClick={toggleExpand}
              onMouseEnter={e => { e.currentTarget.style.borderColor = 'rgba(108,71,220,0.35)'; e.currentTarget.style.boxShadow = `0 0 0 1px rgba(108,71,220,0.1), inset 0 0 24px rgba(108,71,220,0.06)` }}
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
                          background: 'rgba(255,255,255,0.02)', borderRadius: 5,
                          padding: '5px 6px', border: `1px solid ${accent}18`,
                          display: 'flex', alignItems: 'center', gap: 4,
                        }}>
                          <span style={{ width: 4, height: 4, borderRadius: '50%', background: accent, flexShrink: 0 }} />
                          <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {(w as { label?: string }).label || w.type}
                          </span>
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
        </div>

        {/* Divider */}
        <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, margin: '0 16px', flexShrink: 0 }} />

        {/* Pending approvals */}
        {pendingActions.length > 0 && (
          <div style={{ padding: '12px 16px', flexShrink: 0 }}>
            <div style={{ fontFamily: T.mono, fontSize: 10, fontWeight: 600, color: T.t3, letterSpacing: '0.18em', marginBottom: 8 }}>
              AGUARDANDO APROVAÇÃO
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              {pendingActions.map(p => (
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
              ))}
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
            {/* AI card */}
            <div style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 10, padding: 12, gridColumn: 'span 2' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div>
                  <div style={{ fontFamily: T.mono, fontSize: 9, fontWeight: 600, color: T.t3, letterSpacing: '0.08em', marginBottom: 5 }}>INTELIGÊNCIA ARTIFICIAL</div>
                  <div style={{ fontFamily: T.sans, fontSize: 13, fontWeight: 600, color: T.t1 }}>Gemini 2.5 Flash</div>
                  <div style={{ fontFamily: T.mono, fontSize: 9, color: T.t3, marginTop: 3 }}>Function calling · localhost:8000</div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                  <span style={{ width: 5, height: 5, borderRadius: '50%', background: connected ? T.green : T.rose, boxShadow: `0 0 6px ${connected ? T.green : T.rose}` }} />
                  <span style={{ fontFamily: T.mono, fontSize: 10, color: connected ? T.green : T.rose }}>
                    {connected ? 'ATIVO' : 'OFFLINE'}
                  </span>
                </div>
              </div>
            </div>

            {/* Latency card */}
            <div style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 10, padding: 12 }}>
              <div style={{ fontFamily: T.mono, fontSize: 9, fontWeight: 600, color: T.t3, letterSpacing: '0.08em', marginBottom: 6 }}>CONEXÃO</div>
              <div style={{ fontFamily: T.mono, fontSize: 15, fontWeight: 700, color: connected ? T.t2 : T.t4, fontVariantNumeric: 'tabular-nums' }}>
                {connected ? <>8<span style={{ fontSize: 10, color: T.t3 }}>ms</span></> : '—'}
              </div>
              <div style={{ fontFamily: T.sans, fontSize: 10, color: T.t3, marginTop: 6 }}>
                {connected ? '1 dispositivo' : 'sem conexão'}
              </div>
            </div>

            {/* Clock card */}
            <div style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 10, padding: 12 }}>
              <div style={{ fontFamily: T.mono, fontSize: 9, fontWeight: 600, color: T.t3, letterSpacing: '0.08em', marginBottom: 6 }}>HORÁRIO LOCAL</div>
              <div style={{ fontFamily: T.mono, fontSize: 15, fontWeight: 700, color: T.t1, fontVariantNumeric: 'tabular-nums' }}>
                {pad(now.getHours())}:{pad(now.getMinutes())}
              </div>
              <div style={{ fontFamily: T.mono, fontSize: 9, fontWeight: 500, color: T.t3, marginTop: 6 }}>GMT−3</div>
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
    </div>
  )
}
