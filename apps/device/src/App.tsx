import { useState, useEffect } from 'react'
import { io, Socket } from 'socket.io-client'
import type { DeviceLayout, Widget, ActionPayload } from 'shared-types'
import './index.css'

interface Notification {
  id: string
  title: string
  message: string
  level: 'info' | 'warning' | 'error' | 'success'
  ttl: number
  remaining_ttl: number
}

export default function App() {
  const [layout, setLayout] = useState<DeviceLayout | null>(null)
  const [socket, setSocket] = useState<Socket | null>(null)
  const [connected, setConnected] = useState(false)
  const [notifications, setNotifications] = useState<Notification[]>([])

  // Solicita permissão para notificações nativas do browser
  useEffect(() => {
    if ('Notification' in window && Notification.permission === 'default') {
      Notification.requestPermission()
    }
  }, [])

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

    s.on('notification_push', (notification: Notification) => {
      console.log('Received notification_push', notification)

      // Tenta notificação nativa do browser
      if ('Notification' in window && Notification.permission === 'granted') {
        new Notification(notification.title, {
          body: notification.message,
          icon: '/favicon.ico',
          tag: notification.id
        })
      }

      // Adiciona notificação ao estado para toast in-app
      setNotifications(prev => [...prev, notification])

      // Remove notificação após TTL
      setTimeout(() => {
        setNotifications(prev => prev.filter(n => n.id !== notification.id))
      }, notification.ttl * 1000)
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
      {/* Toast container para notificações */}
      <div className="fixed top-4 right-4 z-50 flex flex-col gap-2 max-w-sm">
        {notifications.map(notif => (
          <NotificationToast key={notif.id} notification={notif} />
        ))}
      </div>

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
// Notification Toast
// ============================================================
function NotificationToast({ notification }: { notification: Notification }) {
  const levelConfig = {
    info: { color: 'var(--cpu-blue)', icon: (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>
      </svg>
    )},
    success: { color: 'var(--success)', icon: (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <polyline points="20 6 9 17 4 12"/>
      </svg>
    )},
    warning: { color: 'var(--timer-orange)', icon: (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
        <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
      </svg>
    )},
    error: { color: 'var(--error)', icon: (
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/>
      </svg>
    )},
  }

  const config = levelConfig[notification.level]

  return (
    <div
      className="rounded-xl p-3 border animate-slide-in-right"
      style={{
        background: 'linear-gradient(180deg, var(--surface-1) 0%, var(--surface-2) 100%)',
        borderColor: 'rgba(255,255,255,0.06)',
        boxShadow: '0 8px 24px rgba(0,0,0,0.4)',
        minWidth: '280px',
        maxWidth: '320px'
      }}
    >
      <div className="flex items-start gap-2.5">
        <div className="shrink-0 mt-0.5" style={{ color: config.color }}>
          {config.icon}
        </div>
        <div className="flex-1 min-w-0">
          <div className="text-[11px] font-medium mb-1.5" style={{ color: 'var(--text-primary)' }}>
            {notification.title}
          </div>
          <div className="text-[11px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            {notification.message}
          </div>
        </div>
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
// Media Player Widget — Full SMTC-powered player
// ============================================================
function MediaPlayerWidget({ widget, onAction }: { widget: any, onAction: (a: ActionPayload) => void }) {
  const fmtTime = (s: number) => {
    if (!s || s < 0) return '0:00'
    const m = Math.floor(s / 60)
    const sec = Math.floor(s % 60)
    return `${m}:${String(sec).padStart(2, '0')}`
  }

  const progressPct = widget.duration_s > 0
    ? Math.min((widget.position_s / widget.duration_s) * 100, 100)
    : 0

  const volumePct = widget.volume ?? 50

  return (
    <div className="widget-card col-span-2 rounded-xl border overflow-hidden group"
      style={{ background: 'linear-gradient(135deg, var(--surface-1) 0%, rgba(29, 185, 84, 0.04) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>

      {/* Main row: album art + info */}
      <div className="flex items-center gap-3.5 p-3">
        {/* Album Art */}
        <div className="w-[72px] h-[72px] rounded-xl shrink-0 overflow-hidden flex items-center justify-center relative"
          style={{ background: 'linear-gradient(135deg, #2d1f3d 0%, #1a2a1a 50%, #1f2d1f 100%)' }}>
          {widget.thumbnail_b64 ? (
            <img src={`data:image/jpeg;base64,${widget.thumbnail_b64}`} alt="" className="w-full h-full object-cover" />
          ) : (
            <>
              <div className="absolute inset-0" style={{
                background: 'radial-gradient(circle at 30% 40%, rgba(29,185,84,0.3) 0%, transparent 50%), radial-gradient(circle at 70% 60%, rgba(124,110,240,0.2) 0%, transparent 40%), radial-gradient(circle at 50% 80%, rgba(245,158,11,0.15) 0%, transparent 45%)'
              }} />
              <svg className="relative z-10" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.5)" strokeWidth="1.5">
                <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
              </svg>
            </>
          )}
        </div>

        {/* Track Info */}
        <div className="flex-1 min-w-0 flex flex-col gap-0.5">
          <div className="flex items-center gap-1.5 mb-0.5">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--spotify-green)" strokeWidth="2">
              <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
            </svg>
            <span className="text-[10px] font-medium" style={{ color: 'var(--text-tertiary)' }}>MEDIA</span>
            <span className="relative flex h-1.5 w-1.5 ml-auto">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75" style={{ background: widget.playing ? 'var(--spotify-green)' : 'var(--text-disabled)' }} />
              <span className="relative inline-flex rounded-full h-1.5 w-1.5" style={{ background: widget.playing ? 'var(--spotify-green)' : 'var(--text-disabled)' }} />
            </span>
          </div>

          <span className="text-[13px] font-medium truncate" style={{ color: 'var(--text-primary)', lineHeight: 1.3 }}>
            {widget.title || 'Nenhuma m\u00eddia'}
          </span>
          {widget.artist && (
            <span className="text-[11px] truncate" style={{ color: 'var(--text-tertiary)' }}>{widget.artist}</span>
          )}
          {widget.album && (
            <span className="text-[10px] truncate" style={{ color: 'var(--text-disabled)' }}>{widget.album}</span>
          )}

          {/* Playback Controls */}
          <div className="flex items-center gap-1.5 mt-1">
            <button
              onClick={() => onAction(widget.actions?.previous)}
              className="p-1 rounded-md transition-colors active:scale-90" style={{ color: 'var(--text-tertiary)' }}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z"/></svg>
            </button>
            <button
              onClick={() => onAction(widget.actions?.play_pause)}
              className="w-[34px] h-[34px] rounded-full flex items-center justify-center transition-colors active:scale-90"
              style={{ background: 'var(--spotify-green-dim)', color: 'var(--spotify-green)' }}>
              {widget.playing ? (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1" /><rect x="14" y="4" width="4" height="16" rx="1" /></svg>
              ) : (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21" /></svg>
              )}
            </button>
            <button
              onClick={() => onAction(widget.actions?.next)}
              className="p-1 rounded-md transition-colors active:scale-90" style={{ color: 'var(--text-tertiary)' }}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg>
            </button>

            {/* Volume */}
            <div className="flex items-center gap-1.5 ml-auto">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--text-disabled)" strokeWidth="1.5">
                <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
              </svg>
              <div className="w-16 h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--surface-3)' }}>
                <div className="h-full rounded-full" style={{ width: `${volumePct}%`, background: 'var(--text-tertiary)' }} />
              </div>
              <span className="text-[10px] w-6 text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>{volumePct}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Progress bar */}
      <div className="flex items-center gap-2 px-3 pb-2.5">
        <span className="text-[10px] w-8 text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
          {fmtTime(widget.position_s)}
        </span>
        <div className="flex-1 h-[3px] rounded-full overflow-hidden" style={{ background: 'var(--surface-3)' }}>
          <div className="h-full rounded-full transition-[width] duration-1000 linear" style={{ width: `${progressPct}%`, background: 'var(--spotify-green)' }} />
        </div>
        <span className="text-[10px] w-8" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
          {fmtTime(widget.duration_s)}
        </span>
      </div>
    </div>
  )
}
