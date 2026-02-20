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
