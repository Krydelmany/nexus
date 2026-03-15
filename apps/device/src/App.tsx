import { useState, useEffect } from 'react'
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
