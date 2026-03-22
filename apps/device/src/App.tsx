import { useState, useEffect, useRef } from 'react'
import { io, Socket } from 'socket.io-client'
import type { DeviceLayout, Widget, ActionPayload } from 'shared-types'
import './index.css'

export default function App() {
  const [layout, setLayout] = useState<DeviceLayout | null>(null)
  const [socket, setSocket] = useState<Socket | null>(null)
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    const s = io('http://localhost:8000')
    setSocket(s)

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'device' })
    })

    s.on('config_update', (payload: any) => {
      console.log('Received config_update', payload)
      if (payload && payload.layout) {
        setLayout(payload.layout)
      }
    })

    s.on('disconnect', () => setConnected(false))

    return () => { s.disconnect() }
  }, [])

  const handleAction = (action: ActionPayload) => {
    if (socket && socket.connected) {
      console.log('Emitting button_press:', action)
      socket.emit('button_press', action)
    }
  }

  const columns = layout?.columns || 2

  return (
    <div className="flex flex-col h-screen" style={{ background: 'var(--bg)' }}>
      {/* Screen content */}
      <div className="flex-1 overflow-y-auto nexus-scroll p-2.5">
        {!layout ? (
          <div className="flex items-center justify-center h-full text-center">
            <div>
              <div className="text-2xl mb-2">📱</div>
              <p className="text-xs" style={{ color: 'var(--text-disabled)' }}>Aguardando layout...</p>
              <p className="text-[10px] mt-1" style={{ color: 'var(--text-disabled)' }}>Configure via Desktop</p>
            </div>
          </div>
        ) : (
          <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>
            {layout.widgets.map((w, idx) => (
              <WidgetRenderer key={w.id || idx} widget={w} onAction={handleAction} />
            ))}
          </div>
        )}
      </div>

      {/* Bottom status bar */}
      <div className="flex items-center justify-between px-3 py-1.5 shrink-0 border-t" style={{ borderColor: 'var(--border)' }}>
        <div className="flex items-center gap-1.5">
          <span className={`w-1.5 h-1.5 rounded-full ${connected ? 'bg-green-500' : 'bg-red-500'}`} />
          <span className="text-[10px]" style={{ color: 'var(--text-disabled)' }}>
            {connected ? 'Nexus Core' : 'Offline'}
          </span>
        </div>
        <span className="text-[10px]" style={{ color: 'var(--text-disabled)', fontFamily: 'var(--font-mono)' }}>
          {layout ? `${layout.widgets.length} widget${layout.widgets.length !== 1 ? 's' : ''}` : '—'}
        </span>
      </div>
    </div>
  )
}

// ============================================================
// Widget Router
// ============================================================
function WidgetRenderer({ widget, onAction }: { widget: Widget, onAction: (action: ActionPayload) => void }) {
  switch (widget.type) {
    case 'button':
      return <ButtonWidget widget={widget} onAction={onAction} />
    case 'slider':
      return <SliderWidget widget={widget} onAction={onAction} />
    case 'text':
      return <TextWidget widget={widget} />
    case 'timer':
      return <TimerWidget widget={widget as any} onAction={onAction} />
    case 'stat':
      return <StatWidget widget={widget as any} />
    case 'media_player':
      return <MediaPlayerWidget widget={widget as any} onAction={onAction} />
    default:
      return (
        <div className="rounded-xl p-3 border" style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.04)' }}>
          <span className="text-[11px]" style={{ color: 'var(--text-tertiary)' }}>
            Widget desconhecido: {(widget as any).type}
          </span>
        </div>
      )
  }
}

// ============================================================
// Button Widget
// ============================================================
function ButtonWidget({ widget, onAction }: { widget: any, onAction: (a: ActionPayload) => void }) {
  return (
    <button
      onClick={() => onAction(widget.action)}
      className="widget-card flex flex-col items-center justify-center p-4 rounded-xl border cursor-pointer active:scale-95 transition-transform"
      style={{
        background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(124, 110, 240, 0.04) 100%)',
        borderColor: 'rgba(255,255,255,0.04)',
      }}
    >
      {widget.icon && <span className="text-2xl mb-1">{widget.icon}</span>}
      <span className="text-xs font-medium" style={{ color: 'var(--text-primary)' }}>{widget.label}</span>
    </button>
  )
}

// ============================================================
// Slider Widget
// ============================================================
function SliderWidget({ widget, onAction }: { widget: any, onAction: (a: ActionPayload) => void }) {
  const pct = widget.max > widget.min ? ((widget.value - widget.min) / (widget.max - widget.min)) * 100 : 0

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col col-span-2"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(29, 185, 84, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--spotify-green)" strokeWidth="1.5">
          <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label}</span>
      </div>
      <div className="flex items-center gap-3">
        <div className="flex-1 h-1.5 rounded-full overflow-hidden cursor-pointer" style={{ background: 'var(--surface-3)' }}>
          <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: 'var(--spotify-green)' }} />
        </div>
        <span className="text-xs font-medium min-w-[24px] text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>{widget.value}</span>
      </div>
      <input
        type="range"
        min={widget.min}
        max={widget.max}
        defaultValue={widget.value}
        onChange={(e) => onAction({ ...widget.action, args: { value: e.target.value } })}
        className="w-full mt-2 h-1 appearance-none cursor-pointer opacity-0 absolute"
      />
    </div>
  )
}

// ============================================================
// Text Widget — System stats / general text
// ============================================================
function TextWidget({ widget }: { widget: any }) {
  const [content, setContent] = useState(widget.content)

  useEffect(() => {
    setContent(widget.content)
    let interval: any

    const command = widget.action?.command || ''
    const id = widget.id || ''

    if (command === 'time.display' || id.includes('time') || widget.label.toLowerCase().includes('horário')) {
      const update = () => setContent(new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }))
      update()
      interval = setInterval(update, 1000)
    } else if (command === 'weather.display' || id.includes('weather') || widget.label.toLowerCase().includes('tempo')) {
      setContent('Buscando satélite...')
      const tempInterval = setTimeout(() => {
        const temps = ['24°C ☀️', '22°C ☁️', '26°C 🌤️']
        setContent(temps[Math.floor(Math.random() * temps.length)])
      }, 1500)
      return () => clearTimeout(tempInterval)
    }

    return () => { if (interval) clearInterval(interval) }
  }, [widget.content, widget.action?.command, widget.id, widget.label])

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col col-span-2"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(59, 130, 246, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--cpu-blue)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="4" y="4" width="16" height="16" rx="2" /><rect x="9" y="9" width="6" height="6" />
          <line x1="9" y1="2" x2="9" y2="4" /><line x1="15" y1="2" x2="15" y2="4" />
          <line x1="9" y1="20" x2="9" y2="22" /><line x1="15" y1="20" x2="15" y2="22" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label}</span>
      </div>
      <pre className="text-[11px] leading-relaxed whitespace-pre-wrap" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
        {content}
      </pre>
    </div>
  )
}

// ============================================================
// Timer Widget — Circular progress ring
// ============================================================
function TimerWidget({ widget, onAction }: { widget: any, onAction: (a: ActionPayload) => void }) {
  const circumference = 2 * Math.PI * 34
  const pct = widget.duration > 0 ? widget.remaining / widget.duration : 0
  const offset = circumference * (1 - pct)
  const mins = Math.floor((widget.remaining || 0) / 60)
  const secs = (widget.remaining || 0) % 60

  return (
    <div
      onClick={() => onAction({ command: 'timer.toggle', args: { widget_state: widget } })}
      className="widget-card rounded-xl p-3.5 border flex flex-col cursor-pointer active:scale-95 transition-transform"
      style={{
        background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(245, 158, 11, 0.03) 100%)',
        borderColor: widget.running ? 'rgba(245, 158, 11, 0.15)' : 'rgba(255,255,255,0.04)',
      }}
    >
      <div className="flex items-center gap-1.5 mb-1">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--timer-orange)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15 15" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label || 'Timer'}</span>
      </div>
      <div className="flex-1 flex flex-col items-center justify-center gap-1.5">
        <div className="relative w-20 h-20 flex items-center justify-center">
          <svg className="timer-ring w-20 h-20" viewBox="0 0 80 80">
            <circle cx="40" cy="40" r="34" fill="none" stroke="var(--surface-3)" strokeWidth="3" />
            <circle className="timer-arc" cx="40" cy="40" r="34" fill="none" stroke="var(--timer-orange)" strokeWidth="3" strokeLinecap="round"
              strokeDasharray={circumference} strokeDashoffset={offset} transform="rotate(-90 40 40)" />
          </svg>
          <span className="absolute text-base font-medium" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)', fontFeatureSettings: '"tnum"' }}>
            {String(mins).padStart(2, '0')}:{String(secs).padStart(2, '0')}
          </span>
        </div>
        <span className="text-[10px] font-medium uppercase tracking-widest" style={{ color: widget.running ? 'var(--timer-orange)' : 'var(--text-disabled)' }}>
          {widget.running ? 'Em progresso' : 'Pausado'}
        </span>
      </div>
    </div>
  )
}

// ============================================================
// Stat Widget — HTTP Monitor live data
// ============================================================
function StatWidget({ widget }: { widget: any }) {
  const isLoading = widget.value === '--'

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col relative overflow-hidden"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(34, 211, 238, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      {/* Live dot */}
      <div className="absolute top-2.5 right-3">
        <span className="relative flex h-1.5 w-1.5">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75" />
          <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-cyan-500" />
        </span>
      </div>
      <div className="flex items-center gap-1.5 mb-1">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--stat-cyan)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label}</span>
      </div>
      <div className="flex-1 flex flex-col gap-1">
        <div className="flex items-baseline gap-1">
          <span className={`text-2xl font-medium ${isLoading ? 'animate-pulse' : ''}`}
            style={{ fontFamily: 'var(--font-mono)', color: isLoading ? 'var(--text-disabled)' : 'var(--text-primary)', fontFeatureSettings: '"tnum"', letterSpacing: '-0.02em' }}>
            {widget.value}
          </span>
          {widget.unit && !isLoading && (
            <span className="text-sm" style={{ color: 'var(--text-tertiary)' }}>{widget.unit}</span>
          )}
        </div>
        {widget.last_updated && (
          <span className="text-[10px]" style={{ color: 'var(--text-disabled)' }}>Atualizado às {widget.last_updated}</span>
        )}
      </div>
    </div>
  )
}

// ============================================================
// Touch Slider — Reusable touch-friendly slider (volume, seek)
// Uses Pointer Events + setPointerCapture for reliable drag
// ============================================================
function TouchSlider({ value, trackColor, fillColor, height, knob, onChange, onChangeEnd }: {
  value: number
  trackColor?: string
  fillColor?: string
  height?: string
  knob?: boolean
  onChange: (v: number) => void
  onChangeEnd: (v: number) => void
}) {
  const barRef = useRef<HTMLDivElement>(null)
  const [dragging, setDragging] = useState(false)
  const draggingRef = useRef(false)
  const lastCommitRef = useRef(0)

  const clamp = (clientX: number) => {
    const rect = barRef.current?.getBoundingClientRect()
    if (!rect || rect.width === 0) return value
    return Math.round(Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100)))
  }

  const showKnob = knob ?? true
  const h = height ?? '6px'
  const track = trackColor ?? 'rgba(255,255,255,0.08)'
  const fill = fillColor ?? 'rgba(255,255,255,0.45)'

  return (
    <div
      ref={barRef}
      className="relative flex-1 h-8 flex items-center touch-none select-none cursor-pointer"
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId)
        draggingRef.current = true
        setDragging(true)
        onChange(clamp(e.clientX))
      }}
      onPointerMove={(e) => {
        if (!draggingRef.current) return
        const v = clamp(e.clientX)
        onChange(v)
        const now = Date.now()
        if (now - lastCommitRef.current > 200) {
          lastCommitRef.current = now
          onChangeEnd(v)
        }
      }}
      onPointerUp={(e) => {
        if (!draggingRef.current) return
        draggingRef.current = false
        setDragging(false)
        onChangeEnd(clamp(e.clientX))
      }}
    >
      <div className="w-full rounded-full overflow-hidden" style={{ background: track, height: h }}>
        <div className="h-full rounded-full" style={{
          width: `${value}%`,
          background: fill,
          transition: dragging ? 'none' : 'width 150ms ease',
        }} />
      </div>
      {showKnob && (
        <div className="absolute rounded-full -ml-[7px] pointer-events-none" style={{
          left: `${value}%`,
          width: '14px',
          height: '14px',
          background: '#fff',
          boxShadow: '0 1px 6px rgba(0,0,0,0.4)',
          transition: dragging ? 'transform 80ms ease' : 'left 150ms ease, transform 80ms ease',
          transform: dragging ? 'scale(1.3)' : 'scale(1)',
          opacity: dragging ? 1 : 0,
        }} />
      )}
    </div>
  )
}

// ============================================================
// Media Player Widget — Glassmorphism player (touch-first)
// ============================================================
function MediaPlayerWidget({ widget, onAction }: { widget: any, onAction: (a: ActionPayload) => void }) {
  const [localVolume, setLocalVolume] = useState<number | null>(null)
  const [seekProgress, setSeekProgress] = useState<number | null>(null)
  const [artLoading, setArtLoading] = useState(false)
  const volumeResetRef = useRef<number>(0)
  const seekResetRef = useRef<number>(0)
  const prevTitleRef = useRef(widget.title)
  const prevThumbRef = useRef(widget.thumbnail_b64)

  // ── Client-side interpolation (padrão Vencord) ──
  // Guarda a posição reportada pelo server e o timestamp de quando chegou.
  // O client avança sozinho com setInterval e re-sincroniza quando chega dado novo.
  const [interpPosition, setInterpPosition] = useState(widget.position_s ?? 0)
  const syncTimestampRef = useRef(Date.now())
  const serverPositionRef = useRef(widget.position_s ?? 0)

  // Re-sync quando o server manda posição nova
  useEffect(() => {
    serverPositionRef.current = widget.position_s ?? 0
    syncTimestampRef.current = Date.now()
    setInterpPosition(widget.position_s ?? 0)
  }, [widget.position_s])

  // Avança posição localmente a cada segundo enquanto tocando
  useEffect(() => {
    if (!widget.playing) return
    const interval = setInterval(() => {
      setInterpPosition(prev => {
        const next = prev + 1
        // Não ultrapassa a duração
        return widget.duration_s > 0 ? Math.min(next, widget.duration_s) : next
      })
    }, 1000)
    return () => clearInterval(interval)
  }, [widget.playing, widget.position_s, widget.duration_s])

  // Detect title change → reset progress + shimmer on art
  useEffect(() => {
    if (widget.title !== prevTitleRef.current) {
      prevTitleRef.current = widget.title
      setArtLoading(true)
      // Reseta progresso interpolado quando muda de música
      setInterpPosition(0)
      syncTimestampRef.current = Date.now()
    }
  }, [widget.title])

  useEffect(() => {
    if (widget.thumbnail_b64 !== prevThumbRef.current) {
      prevThumbRef.current = widget.thumbnail_b64
      setArtLoading(false)
    }
  }, [widget.thumbnail_b64])

  const fmtTime = (s: number) => {
    if (!s || s < 0) return '0:00'
    return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
  }

  // Posição interpolada localmente (flui suave, não depende do server a cada segundo)
  const currentPositionS = seekProgress !== null && widget.duration_s > 0
    ? Math.round((seekProgress / 100) * widget.duration_s)
    : interpPosition

  const progressPct = widget.duration_s > 0
    ? Math.min((interpPosition / widget.duration_s) * 100, 100)
    : 0

  const displayVolume = localVolume ?? (widget.volume ?? 50)
  const displayProgress = seekProgress ?? progressPct

  return (
    <div className="media-player col-span-2 rounded-2xl overflow-hidden relative">
      {/* Ambient background from album art */}
      {widget.thumbnail_b64 && (
        <div className="absolute inset-0 pointer-events-none" style={{
          backgroundImage: `url(data:image/jpeg;base64,${widget.thumbnail_b64})`,
          backgroundSize: 'cover',
          backgroundPosition: 'center',
          filter: 'blur(40px) brightness(0.35) saturate(1.6)',
          transform: 'scale(1.3)',
        }} />
      )}

      {/* Glass overlay */}
      <div className="absolute inset-0 pointer-events-none" style={{
        background: 'linear-gradient(180deg, rgba(18,18,22,0.55) 0%, rgba(10,10,14,0.8) 100%)',
      }} />

      {/* Content */}
      <div className="relative z-10">
        {/* Album art + track info */}
        <div className="flex gap-4 p-4 pb-2">
          {/* Large Album Art */}
          <div className="w-[100px] h-[100px] rounded-2xl shrink-0 overflow-hidden flex items-center justify-center relative"
            style={{
              background: 'linear-gradient(135deg, rgba(60,50,80,0.6) 0%, rgba(30,50,30,0.6) 100%)',
              boxShadow: '0 8px 24px rgba(0,0,0,0.5)',
            }}>
            {widget.thumbnail_b64 ? (
              <img src={`data:image/jpeg;base64,${widget.thumbnail_b64}`} alt="" className="w-full h-full object-cover" />
            ) : (
              <>
                <div className="absolute inset-0" style={{
                  background: 'radial-gradient(circle at 30% 40%, rgba(255,255,255,0.08) 0%, transparent 50%), radial-gradient(circle at 70% 60%, rgba(255,255,255,0.04) 0%, transparent 40%)'
                }} />
                <svg className="relative z-10" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.35)" strokeWidth="1.5">
                  <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
                </svg>
              </>
            )}
            {artLoading && <div className="art-shimmer absolute inset-0" />}
          </div>

          {/* Track Info + Controls */}
          <div className="flex-1 min-w-0 flex flex-col justify-between py-1">
            <div className="flex flex-col gap-0.5">
              <span className="text-[15px] font-semibold truncate" style={{ color: '#fff', lineHeight: 1.3, letterSpacing: '-0.01em' }}>
                {widget.title || 'Nenhuma m\u00eddia'}
              </span>
              {widget.artist && (
                <span className="text-[12px] truncate" style={{ color: 'rgba(255,255,255,0.55)' }}>{widget.artist}</span>
              )}
              {widget.album && (
                <span className="text-[11px] truncate" style={{ color: 'rgba(255,255,255,0.3)' }}>{widget.album}</span>
              )}
            </div>

            {/* Playback controls */}
            <div className="flex items-center gap-6 mt-2">
              <button
                onClick={() => onAction(widget.actions?.previous)}
                className="media-skip media-skip-prev w-10 h-10 flex items-center justify-center"
                style={{ color: 'rgba(255,255,255,0.7)' }}>
                <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z"/></svg>
              </button>
              <button
                onClick={() => onAction(widget.actions?.play_pause)}
                className="media-play w-[46px] h-[46px] rounded-full flex items-center justify-center"
                style={{ background: 'rgba(255,255,255,0.15)', backdropFilter: 'blur(8px)', color: '#fff' }}>
                {widget.playing ? (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1.5" /><rect x="14" y="4" width="4" height="16" rx="1.5" /></svg>
                ) : (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><polygon points="7 3 21 12 7 21" /></svg>
                )}
              </button>
              <button
                onClick={() => onAction(widget.actions?.next)}
                className="media-skip media-skip-next w-10 h-10 flex items-center justify-center"
                style={{ color: 'rgba(255,255,255,0.7)' }}>
                <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg>
              </button>
            </div>
          </div>
        </div>

        {/* Progress bar */}
        <div className="px-4 pt-1">
          <TouchSlider
            value={displayProgress}
            trackColor="rgba(255,255,255,0.1)"
            fillColor="rgba(255,255,255,0.5)"
            height="4px"
            knob={true}
            onChange={(v) => {
              setSeekProgress(v)
              clearTimeout(seekResetRef.current)
            }}
            onChangeEnd={(pct) => {
              if (widget.duration_s > 0) {
                const pos = Math.round((pct / 100) * widget.duration_s)
                onAction({ command: 'media.seek', args: { position_s: pos } })
                // Atualiza interpolação local imediatamente (otimista)
                setInterpPosition(pos)
                syncTimestampRef.current = Date.now()
              }
              seekResetRef.current = window.setTimeout(() => setSeekProgress(null), 2000)
            }}
          />
          <div className="flex justify-between mt-0.5 mb-1">
            <span className="text-[10px]" style={{ fontFamily: 'var(--font-mono)', color: 'rgba(255,255,255,0.3)', fontFeatureSettings: '"tnum"' }}>
              {fmtTime(currentPositionS)}
            </span>
            <span className="text-[10px]" style={{ fontFamily: 'var(--font-mono)', color: 'rgba(255,255,255,0.3)', fontFeatureSettings: '"tnum"' }}>
              {fmtTime(widget.duration_s)}
            </span>
          </div>
        </div>

        {/* Volume slider */}
        <div className="flex items-center gap-2.5 px-4 pb-4">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="2" className="shrink-0">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
          </svg>
          <TouchSlider
            value={displayVolume}
            trackColor="rgba(255,255,255,0.1)"
            fillColor="rgba(255,255,255,0.4)"
            height="4px"
            knob={false}
            onChange={(v) => {
              setLocalVolume(v)
              clearTimeout(volumeResetRef.current)
            }}
            onChangeEnd={(v) => {
              onAction({ command: 'media.set_volume', args: { value: v } })
              volumeResetRef.current = window.setTimeout(() => setLocalVolume(null), 1500)
            }}
          />
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="2" className="shrink-0">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" /><path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
          </svg>
          <span className="text-[10px] min-w-[28px] text-right" style={{ fontFamily: 'var(--font-mono)', color: 'rgba(255,255,255,0.35)', fontFeatureSettings: '"tnum"' }}>
            {displayVolume}%
          </span>
        </div>
      </div>
    </div>
  )
}
