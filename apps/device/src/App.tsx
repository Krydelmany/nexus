import { useState, useEffect } from 'react'
import { io, Socket } from 'socket.io-client'
import type { DeviceLayout, Widget, ActionPayload } from 'shared-types'
import './index.css'

export default function App() {
  const [layout, setLayout] = useState<DeviceLayout | null>(null)
  const [socket, setSocket] = useState<Socket | null>(null)
  const [status, setStatus] = useState('Conectando ao Core...')

  useEffect(() => {
    const s = io('http://localhost:8000')
    setSocket(s)

    s.on('connect', () => {
      setStatus('Conectado ao Core')
      s.emit('register', { type: 'device' })
    })

    s.on('config_update', (payload: any) => {
      console.log('Received config_update', payload)
      if (payload && payload.layout) {
        setLayout(payload.layout)
      }
    })

    s.on('disconnect', () => {
      setStatus('Desconectado do Core')
    })

    return () => {
      s.disconnect()
    }
  }, [])

  const handleAction = (action: ActionPayload) => {
    if (socket && socket.connected) {
      console.log('Emitting button_press:', action)
      socket.emit('button_press', action)
    }
  }

  return (
    <div className="min-h-screen bg-neutral-900 text-white p-6 flex flex-col items-center">
      <header className="mb-8 w-full max-w-4xl flex justify-between items-center border-b border-neutral-700 pb-4">
        <h1 className="text-2xl font-bold tracking-tight">Nexus Device UI</h1>
        <div className={`px-3 py-1 rounded-full text-sm font-medium ${status.includes('Conectado') ? 'bg-green-500/20 text-green-400' : 'bg-red-500/20 text-red-400'}`}>
          {status}
        </div>
      </header>

      <main className="w-full max-w-4xl flex-1">
        {!layout ? (
          <div className="flex bg-neutral-800 rounded-xl p-12 justify-center items-center text-neutral-400 border border-neutral-700 border-dashed">
            Aguardando configuração de layout...
          </div>
        ) : (
          <DynamicRenderer layout={layout} onAction={handleAction} />
        )}
      </main>
    </div>
  )
}

function DynamicRenderer({ layout, onAction }: { layout: DeviceLayout, onAction: (action: ActionPayload) => void }) {
  const columns = layout.columns || 3

  return (
    <div
      className="grid gap-4 w-full"
      style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
    >
      {layout.widgets.map((w, idx) => (
        <WidgetRenderer key={w.id || idx} widget={w} onAction={onAction} />
      ))}
    </div>
  )
}

function WidgetRenderer({ widget, onAction }: { widget: Widget, onAction: (action: ActionPayload) => void }) {
  switch (widget.type) {
    case 'button':
      return (
        <button
          onClick={() => onAction(widget.action)}
          className="flex flex-col items-center justify-center p-6 bg-blue-600 hover:bg-blue-500 active:bg-blue-700 rounded-xl transition-all shadow-lg min-h-[120px]"
        >
          {widget.icon && <span className="text-3xl mb-2">{widget.icon}</span>}
          <span className="font-semibold text-lg">{widget.label}</span>
        </button>
      )
    case 'slider':
      return (
        <div className="flex flex-col p-6 bg-neutral-800 rounded-xl border border-neutral-700 min-h-[120px] justify-center">
          <label className="text-sm text-neutral-400 mb-2">{widget.label}</label>
          <input
            type="range"
            min={widget.min}
            max={widget.max}
            defaultValue={widget.value}
            onChange={(e) => onAction({ ...widget.action, args: { value: e.target.value } })}
            className="w-full h-2 bg-neutral-600 rounded-lg appearance-none cursor-pointer"
          />
        </div>
      )
    case 'text':
      return <TextWidgetRenderer widget={widget} />
    case 'timer':
      return <TimerWidgetRenderer widget={widget as any} onAction={onAction} />
    case 'stat':
      return <StatWidgetRenderer widget={widget as any} />
    default:
      return (
        <div className="p-4 bg-red-900/40 text-red-200 border border-red-800 rounded-xl">
          Unsupported widget: {(widget as any).type}
        </div>
      )
  }
}

function TextWidgetRenderer({ widget }: { widget: any }) {
  const [content, setContent] = useState(widget.content)

  useEffect(() => {
    setContent(widget.content)
    let interval: any

    // Lógica local para preencher intenções geradas pela IA (Intent-Driven UI)
    const command = widget.action?.command || ''
    const id = widget.id || ''

    if (command === 'time.display' || id.includes('time') || widget.label.toLowerCase().includes('horário')) {
      const update = () => setContent(new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }))
      update()
      interval = setInterval(update, 1000) // update every second for the effect
    } else if (command === 'weather.display' || id.includes('weather') || widget.label.toLowerCase().includes('tempo')) {
      setContent('Buscando satélite...')
      const tempInterval = setTimeout(() => {
        const temps = ['24°C ☀️', '22°C ☁️', '26°C 🌤️']
        setContent(temps[Math.floor(Math.random() * temps.length)])
      }, 1500)
      return () => clearTimeout(tempInterval)
    }

    return () => {
      if (interval) clearInterval(interval)
    }
  }, [widget.content, widget.action?.command, widget.id, widget.label])

  return (
    <div className="flex flex-col p-6 bg-neutral-800 rounded-xl border border-neutral-700 justify-center min-h-[120px]">
      <h3 className="text-sm font-semibold text-neutral-400 mb-1">{widget.label}</h3>
      <p className="text-xl font-medium text-emerald-300">{content}</p>
    </div>
  )
}

function TimerWidgetRenderer({ widget, onAction }: { widget: any, onAction: (action: ActionPayload) => void }) {
  const formatTime = (seconds: number) => {
    const mins = Math.floor(seconds / 60)
    const secs = seconds % 60
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
  }

  return (
    <div 
      onClick={() => onAction({ command: 'timer.toggle', args: { widget_state: widget } })}
      className={`flex flex-col p-6 rounded-xl border justify-center min-h-[120px] relative overflow-hidden cursor-pointer transition-colors ${widget.running ? 'bg-neutral-800 border-neutral-700 hover:bg-neutral-700' : 'bg-neutral-900 border-neutral-600 hover:bg-neutral-800'}`}
    >
      <div 
        className={`absolute bottom-0 left-0 h-1 transition-all duration-1000 ease-linear ${widget.running ? 'bg-amber-500' : 'bg-neutral-500'}`}
        style={{ width: `${(widget.remaining / widget.duration) * 100}%` }}
      />
      <h3 className="text-sm font-semibold text-neutral-400 mb-1 uppercase tracking-wider">{widget.label}</h3>
      <div className="flex justify-between items-end">
        <p className={`text-4xl font-mono ${widget.remaining <= 10 && widget.remaining > 0 ? 'text-red-400 animate-pulse' : 'text-amber-300'}`}>
          {formatTime(widget.remaining)}
        </p>
        <span className="text-xs font-bold px-2 py-1 bg-neutral-700 rounded text-neutral-300 mb-1">
          {widget.mode}
        </span>
      </div>
    </div>
  )
}

function StatWidgetRenderer({ widget }: { widget: any }) {
  const isLoading = widget.value === '--'

  return (
    <div className="flex flex-col p-6 bg-neutral-800 rounded-xl border border-neutral-700 justify-center min-h-[120px] relative overflow-hidden">
      <div className="absolute top-0 right-0 mt-2 mr-3">
        <span className="relative flex h-2 w-2">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-2 w-2 bg-cyan-500"></span>
        </span>
      </div>
      <h3 className="text-sm font-semibold text-neutral-400 mb-2 uppercase tracking-wider">{widget.label}</h3>
      <div className="flex items-baseline gap-2">
        <p className={`text-3xl font-bold ${isLoading ? 'text-neutral-500 animate-pulse' : 'text-cyan-300'}`}>
          {widget.value}
        </p>
        {widget.unit && !isLoading && (
          <span className="text-sm text-neutral-400 font-medium">{widget.unit}</span>
        )}
      </div>
      {widget.last_updated && (
        <span className="text-[10px] text-neutral-500 mt-2">
          Atualizado às {widget.last_updated}
        </span>
      )}
    </div>
  )
}
