import { useState, useEffect, useRef } from 'react'
import { io } from 'socket.io-client'
import './index.css'

// ============================================================
// Types
// ============================================================
type PendingWidget = {
  id: string
  actionName: string
  layoutUpdate: any
  timestamp: string
  operation?: 'add_widget' | 'update_widget' | 'remove_widget' | 'reorder_widget'
}

type ChatMessage = {
  role: 'user' | 'model'
  content: string
  isError?: boolean
}

type WidgetData = {
  type: string
  id: string
  label?: string
  [key: string]: any
}

// ============================================================
// Plugin metadata for plugin badges
// ============================================================
const PLUGINS = [
  { name: 'Timer', color: 'bg-amber-500' },
  { name: 'System', color: 'bg-blue-500' },
  { name: 'Media', color: 'bg-green-500' },
  { name: 'HTTP Monitor', color: 'bg-cyan-500' },
]

type QuickAction = { namespace: string; action: string; args: Record<string, any> }

const SUGGESTIONS: { icon: string; text: string; quickAction: QuickAction }[] = [
  { icon: '🎵', text: 'Controle de Mídia', quickAction: { namespace: 'media', action: 'create', args: {} } },
  { icon: '⏱', text: 'Timer de 25 min', quickAction: { namespace: 'timer', action: 'create', args: { mode: 'pomodoro', duration: 1500, label: 'Pomodoro 25min' } } },
  { icon: '📊', text: 'Monitor de CPU', quickAction: { namespace: 'system_stats', action: 'get', args: {} } },
  { icon: '₿', text: 'Preço do Bitcoin', quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd', json_path: 'bitcoin.usd', label: 'Bitcoin', unit: 'USD', interval: 60 } } },
  { icon: '🌡', text: 'Temperatura SP', quickAction: { namespace: 'weather', action: 'get', args: { city: 'São Paulo' } } },
  { icon: '💱', text: 'Cotação do dólar', quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://economia.awesomeapi.com.br/json/last/USD-BRL', json_path: 'USDBRL.bid', label: 'Dólar', unit: 'BRL', interval: 60 } } },
]

// ============================================================
// Main App
// ============================================================
export default function App() {
  const [connected, setConnected] = useState(false)
  const [promptInput, setPromptInput] = useState('')
  const [isGenerating, setIsGenerating] = useState(false)
  const [pendingActions, setPendingActions] = useState<PendingWidget[]>([])
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([])
  const [deviceWidgets, setDeviceWidgets] = useState<WidgetData[]>([])
  const [clearConfirm, setClearConfirm] = useState(false)

  const chatEndRef = useRef<HTMLDivElement>(null)

  // Auto-scroll chat
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chatHistory, isGenerating])

  // Socket.IO
  useEffect(() => {
    const s = io('http://localhost:8000')

    s.on('connect', () => {
      setConnected(true)
      s.emit('register', { type: 'desktop' })
    })

    s.on('disconnect', () => setConnected(false))

    // Listen for device config updates to show in preview
    s.on('config_update', (data: any) => {
      if (data?.layout?.widgets) {
        setDeviceWidgets(data.layout.widgets)
      }
    })

    return () => { s.disconnect() }
  }, [])

  // ========================================
  // Chat handler
  // ========================================
  const handleSend = async () => {
    if (!promptInput.trim() || isGenerating) return
    const userMsg = promptInput.trim()
    setPromptInput('')

    const updatedHistory = [...chatHistory, { role: 'user' as const, content: userMsg }]
    setChatHistory(updatedHistory)
    setIsGenerating(true)

    try {
      const cleanHistory = updatedHistory
        .filter(msg => !msg.isError)
        .slice(-20)

      const res = await fetch('http://localhost:8000/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ history: cleanHistory.map(({ role, content }) => ({ role, content })) })
      })

      if (res.ok) {
        const data = await res.json()
        if (data.error) {
          setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ ${data.error}`, isError: true }])
        } else {
          if (data.text_response) {
            setChatHistory(prev => [...prev, { role: 'model', content: data.text_response }])
          }

          // Handle multi-widget response (e.g. media preset='complete')
          const allWidgets = data.generated_widgets || (data.generated_widget ? [data.generated_widget] : null)

          // Usa o layout resultante calculado pelo backend (cobre ADD, UPDATE, REMOVE, REORDER)
          const computedLayout = data.resulting_layout || (allWidgets ? {
            version: "1.0",
            layout: { columns: 2, widgets: allWidgets }
          } : null)

          if (computedLayout) {
            // Mensagem automática no chat apenas para ADD (quando há widgets gerados)
            if (allWidgets && allWidgets.length > 0 && !data.text_response) {
              let autoMsg: string
              if (data.generated_widgets) {
                autoMsg = `✅ ${allWidgets.length} widgets de mídia gerados (Volume, Play/Pause, Anterior, Próxima)`
              } else {
                const w = allWidgets[0]
                autoMsg = `✅ Widget gerado: ${w.label || w.type}`
                if (w.type === 'timer') autoMsg = `✅ Timer criado: ${w.label} (${w.duration}s, modo ${w.mode})`
                else if (w.type === 'text' && data.plugin_namespace === 'system_stats') autoMsg = `✅ Monitor de sistema gerado.`
                else if (w.type === 'slider') autoMsg = `✅ Controle gerado: ${w.label}`
                else if (w.type === 'stat' && (data.plugin_namespace === 'weather' || w._source_plugin === 'weather')) autoMsg = `✅ Widget de clima criado: ${w.label}`
                else if (w.type === 'stat') autoMsg = `✅ Monitor HTTP criado: ${w.label} (atualiza a cada ${w.interval}s)`
              }
              setChatHistory(prev => [...prev, { role: 'model', content: autoMsg }])
            }

            // Sumário para o card de aprovação
            const opIcons: Record<string, string> = {
              add_widget: '+',
              update_widget: '✏',
              remove_widget: '✕',
              reorder_widget: '↕',
            }
            let summary: string
            if (data.operation && data.operation_summary) {
              const icon = opIcons[data.operation] || '•'
              summary = `${icon} ${data.operation_summary}`
            } else if (data.generated_widgets) {
              summary = `🎵 Painel de Mídia Completo (${allWidgets!.length} widgets)`
            } else {
              const w = allWidgets?.[0]
              summary = `Ação: ${data.plugin_namespace}.${data.action}`
              if (data.plugin_namespace === 'timer' && w) summary = `Timer de ${w.duration || 0}s — modo ${w.mode || 'countdown'}`
              else if (data.plugin_namespace === 'system_stats') summary = 'Monitor de Performance (CPU/RAM)'
              else if (data.plugin_namespace === 'media') summary = `Controle de Mídia — ${w?.label || data.action}`
              else if (data.plugin_namespace === 'http_monitor' && w) summary = `📡 ${w.label} (a cada ${w.interval}s)`
              else if (w) summary = `Widget: ${w.label || w.type || 'desconhecido'}`
            }

            if (data.auto_approve) {
              // Operações confiáveis (ADD, UPDATE, compound remove+add): aplica direto
              try {
                const res = await fetch('http://localhost:8000/api/update_config', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify(computedLayout)
                })
                if (res.ok) {
                  setDeviceWidgets(computedLayout.layout.widgets)
                  // Confirmação no chat quando o LLM não enviou texto (apenas para UPDATE/REMOVE/REORDER)
                  // ADD já tem o autoMsg próprio — evita mensagem duplicada
                  if (!data.text_response && data.operation_summary && data.operation !== 'add_widget') {
                    setChatHistory(prev => [...prev, { role: 'model', content: `✅ ${data.operation_summary}` }])
                  }
                }
              } catch (e) {
                console.error('Auto-approve failed', e)
              }
            } else {
              // Operações destrutivas (REMOVE, REORDER isolado): pede confirmação
              setPendingActions(prev => [{
                id: String(Date.now()),
                actionName: summary,
                layoutUpdate: computedLayout,
                timestamp: new Date().toISOString(),
                operation: data.operation,
              }, ...prev])
            }
          }
        }
      } else {
        setChatHistory(prev => [...prev, { role: 'model', content: '⚠️ Falha na comunicação com o servidor.', isError: true }])
      }
    } catch (e: any) {
      setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ Erro de conexão: ${e.message}`, isError: true }])
    } finally {
      setIsGenerating(false)
    }
  }

  const handleQuickAction = async (qa: QuickAction) => {
    if (isGenerating) return
    setIsGenerating(true)
    try {
      const res = await fetch('http://localhost:8000/api/quick_action', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(qa)
      })
      const data = await res.json()
      if (data.status === 'duplicate') {
        setChatHistory(prev => [...prev, { role: 'model', content: `ℹ️ ${data.message}` }])
      } else if (data.status === 'error') {
        setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ ${data.message}`, isError: true }])
      } else {
        setDeviceWidgets(data.layout.widgets)
      }
    } catch (e: any) {
      setChatHistory(prev => [...prev, { role: 'model', content: `⚠️ Erro: ${e.message}`, isError: true }])
    } finally {
      setIsGenerating(false)
    }
  }

  const clearAllWidgets = async () => {
    if (!clearConfirm) {
      setClearConfirm(true)
      setTimeout(() => setClearConfirm(false), 3000)
      return
    }
    setClearConfirm(false)
    const emptyLayout = { version: '1.0', layout: { columns: 2, widgets: [] } }
    try {
      const res = await fetch('http://localhost:8000/api/update_config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(emptyLayout)
      })
      if (res.ok) setDeviceWidgets([])
    } catch (e) {
      console.error('Clear all failed', e)
    }
  }

  const approveAction = async (id: string, approved: boolean) => {
    const action = pendingActions.find(a => a.id === id)
    setPendingActions(prev => prev.filter(a => a.id !== id))

    if (approved && action) {
      try {
        const res = await fetch('http://localhost:8000/api/update_config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(action.layoutUpdate)
        })
        if (res.ok) {
          setDeviceWidgets(action.layoutUpdate.layout.widgets)
        }
      } catch (e) {
        console.error("Failed to push update", e)
      }
    }
  }

  // ========================================
  // Render
  // ========================================
  return (
    <>
      {/* ============ NAVBAR ============ */}
      <nav className="h-14 flex items-center justify-between px-6 border-b" style={{ borderColor: 'var(--border)', background: 'var(--bg)' }}>
        <div className="flex items-center gap-8">
          {/* Logo */}
          <a href="#" className="flex items-center gap-2.5 no-underline" style={{ color: 'var(--text-primary)' }}>
            <span className="text-[15px] font-semibold tracking-tight">Nexus</span>
          </a>
          {/* Tabs */}
          <div className="flex gap-1">
            <button className="px-3.5 py-1.5 rounded-lg text-[13px] font-medium" style={{ background: 'var(--surface-2)', color: 'var(--text-primary)' }}>Dashboard</button>
            <button className="px-3.5 py-1.5 rounded-lg text-[13px] opacity-50 cursor-not-allowed" style={{ color: 'var(--text-secondary)' }}>Dispositivo</button>
            <button className="px-3.5 py-1.5 rounded-lg text-[13px] opacity-50 cursor-not-allowed" style={{ color: 'var(--text-secondary)' }}>Plugins</button>
            <button className="px-3.5 py-1.5 rounded-lg text-[13px] opacity-50 cursor-not-allowed" style={{ color: 'var(--text-secondary)' }}>Console</button>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5 text-xs" style={{ color: 'var(--text-tertiary)' }}>
            <span className={`w-1.5 h-1.5 rounded-full ${connected ? 'bg-green-500' : 'bg-red-500'}`} />
            <span>{connected ? 'Conectado' : 'Desconectado'}</span>
          </div>
        </div>
      </nav>

      {/* ============ MAIN LAYOUT ============ */}
      <div className="flex flex-1 overflow-hidden">

        {/* ======== CHAT PANEL (Left) ======== */}
        <div className="w-[44%] min-w-[400px] flex flex-col border-r" style={{ borderColor: 'var(--border)' }}>
          {/* Chat Header */}
          <div className="px-6 py-3.5 flex items-center gap-2.5 border-b shrink-0" style={{ borderColor: 'var(--border)' }}>
            <span className="w-2 h-2 rounded-full animate-pulse-glow" style={{ background: 'var(--accent)' }} />
            <span className="text-[15px] font-medium" style={{ color: 'var(--text-primary)' }}>Nexus AI</span>
            <span className="text-xs ml-auto" style={{ color: 'var(--text-tertiary)' }}>
              {connected ? 'Online' : 'Offline'}
            </span>
            {chatHistory.length > 0 && (
              <button
                onClick={() => setChatHistory([])}
                className="text-[10px] px-2 py-0.5 rounded border hover:text-red-400 hover:border-red-500 transition-colors"
                style={{ color: 'var(--text-disabled)', borderColor: 'var(--border)' }}
              >
                Limpar
              </button>
            )}
          </div>

          {/* Chat Messages */}
          <div className="flex-1 overflow-y-auto p-5 flex flex-col gap-5 nexus-scroll">
            {chatHistory.length === 0 && (
              <div className="text-center py-12" style={{ color: 'var(--text-disabled)' }}>
                <p className="text-sm">Descreva o que deseja e a IA irá configurar o dispositivo.</p>
              </div>
            )}
            {chatHistory.map((msg, idx) => (
              <div key={idx} className={`flex flex-col gap-1.5 max-w-[90%] ${msg.role === 'user' ? 'self-end items-end' : 'self-start items-start'}`}>
                <span className="text-[11px] font-medium uppercase tracking-wider flex items-center gap-1" style={{ color: 'var(--text-tertiary)' }}>
                  {msg.role === 'user' ? 'Você' : <><span className="w-1.5 h-1.5 rounded-full inline-block" style={{ background: 'var(--accent)' }} /> Nexus</>}
                </span>
                {msg.role === 'user' ? (
                  <div className="px-4 py-3 rounded-2xl rounded-br-sm text-sm leading-relaxed" style={{ background: 'var(--surface-2)', color: 'var(--text-primary)' }}>
                    {msg.content}
                  </div>
                ) : (
                  <div
                    className={`px-3.5 py-3 border-l-2 text-sm leading-relaxed ${msg.isError ? 'border-red-500 text-red-400' : ''}`}
                    style={msg.isError ? {} : { borderColor: 'var(--accent)', color: 'var(--text-secondary)' }}
                  >
                    {msg.content}
                  </div>
                )}
              </div>
            ))}
            {isGenerating && (
              <div className="flex flex-col gap-1.5 self-start items-start">
                <span className="text-[11px] font-medium uppercase tracking-wider flex items-center gap-1" style={{ color: 'var(--text-tertiary)' }}>
                  <span className="w-1.5 h-1.5 rounded-full inline-block" style={{ background: 'var(--accent)' }} /> Nexus
                </span>
                <div className="flex items-center gap-1 pl-3.5 border-l-2" style={{ borderColor: 'var(--accent)' }}>
                  <span className="w-[5px] h-[5px] rounded-full animate-typing" style={{ background: 'var(--text-tertiary)' }} />
                  <span className="w-[5px] h-[5px] rounded-full animate-typing-delay-1" style={{ background: 'var(--text-tertiary)' }} />
                  <span className="w-[5px] h-[5px] rounded-full animate-typing-delay-2" style={{ background: 'var(--text-tertiary)' }} />
                </div>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Chat Input */}
          <div className="px-6 py-3 border-t shrink-0" style={{ borderColor: 'var(--border)' }}>
            <div className="flex items-center gap-3 rounded-xl px-4 py-1 border chat-input-ring" style={{ background: 'var(--surface-2)', borderColor: 'var(--border)' }}>
              <input
                type="text"
                placeholder="Descreva o que deseja configurar..."
                className="flex-1 bg-transparent border-none outline-none text-sm py-2"
                style={{ color: 'var(--text-primary)', fontFamily: 'var(--font-sans)' }}
                value={promptInput}
                onChange={e => setPromptInput(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleSend()}
              />
              <button
                onClick={handleSend}
                disabled={isGenerating || !promptInput.trim()}
                className="w-9 h-9 flex items-center justify-center rounded-lg shrink-0 transition-colors hover:translate-x-0.5"
                style={{ color: promptInput.trim() ? 'var(--accent)' : 'var(--text-tertiary)' }}
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="5" y1="12" x2="19" y2="12" />
                  <polyline points="12 5 19 12 12 19" />
                </svg>
              </button>
            </div>
          </div>
        </div>

        {/* ======== RIGHT PANEL ======== */}
        <div className="flex-1 flex flex-col overflow-y-auto nexus-scroll min-w-0">

          {/* Pending Approval — Minimal Toast */}
          {pendingActions.length > 0 && (
            <div className="px-8 pt-4">
              {pendingActions.map(action => {
                const opDotColor: Record<string, string> = {
                  add_widget: 'bg-green-500',
                  update_widget: 'bg-blue-500',
                  remove_widget: 'bg-red-500',
                  reorder_widget: 'bg-purple-500',
                }
                const dotColor = action.operation ? (opDotColor[action.operation] ?? 'bg-amber-500') : 'bg-amber-500'
                return (
                <div key={action.id} className="flex items-center gap-3 px-4 py-3 rounded-xl border mb-2" style={{ background: 'var(--surface-1)', borderColor: 'var(--border)' }}>
                  <span className={`w-2 h-2 rounded-full ${dotColor} shrink-0 animate-pulse`} />
                  <span className="text-sm flex-1 truncate" style={{ color: 'var(--text-secondary)' }}>{action.actionName}</span>
                  <button
                    onClick={() => approveAction(action.id, true)}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium bg-green-600/20 text-green-400 hover:bg-green-600/30 transition-colors"
                  >
                    ✓ Aprovar
                  </button>
                  <button
                    onClick={() => approveAction(action.id, false)}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium hover:text-red-400 transition-colors"
                    style={{ color: 'var(--text-disabled)' }}
                  >
                    ✕
                  </button>
                </div>
                )
              })}
            </div>
          )}

          {/* Device Visualization — Fixed size to represent the real screen */}
          <div className="flex-1 flex flex-col justify-start items-center px-8 py-6 gap-2">
            {deviceWidgets.length > 0 && (
              <div className="w-[560px] flex justify-end">
                <button
                  onClick={clearAllWidgets}
                  className="px-2.5 py-1 rounded-lg text-[11px] border transition-colors"
                  style={clearConfirm
                    ? { background: 'rgba(239,68,68,0.15)', borderColor: 'rgba(239,68,68,0.4)', color: '#f87171' }
                    : { background: 'transparent', borderColor: 'var(--border)', color: 'var(--text-disabled)' }
                  }
                >
                  {clearConfirm ? 'Confirmar limpeza' : 'Limpar tudo'}
                </button>
              </div>
            )}

            <div className="w-[560px] rounded-3xl p-2.5 relative shrink-0"
              style={{
                background: '#131315',
                border: '1.5px solid rgba(255,255,255,0.06)',
                boxShadow: '0 1px 2px rgba(0,0,0,0.3), 0 4px 16px rgba(0,0,0,0.25), 0 12px 40px rgba(0,0,0,0.2), inset 0 1px 0 rgba(255,255,255,0.04)'
              }}
            >
              {/* LED accent */}
              <div className="absolute -bottom-px left-1/2 -translate-x-1/2 h-0.5 rounded-full animate-led-breath" style={{ background: 'var(--accent)', width: 60 }} />

              {/* Bezel */}
              <div className="rounded-2xl overflow-hidden" style={{ background: '#0c0c0e', border: '1px solid #1a1a1e' }}>
                {/* Screen — Fixed height to simulate real 7" LCD */}
                <div className="h-[340px] overflow-y-auto overflow-x-hidden p-2.5 nexus-scroll">
                  <div className="grid grid-cols-2 gap-2">
                    {deviceWidgets.length === 0 ? (
                      <div className="col-span-2 flex items-center justify-center h-[300px] text-center">
                        <div>
                          <div className="text-2xl mb-2">📱</div>
                          <p className="text-xs" style={{ color: 'var(--text-disabled)' }}>Nenhum widget ativo</p>
                          <p className="text-[10px] mt-1" style={{ color: 'var(--text-disabled)' }}>Converse com a IA para criar widgets</p>
                        </div>
                      </div>
                    ) : (
                      deviceWidgets.map(widget => (
                        <DeviceWidget key={widget.id} widget={widget} />
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Device Info Strip */}
          <div className="flex justify-center px-8">
            <div className="flex items-center gap-4 text-[11px] py-2" style={{ color: 'var(--text-disabled)' }}>
              <div className="flex items-center gap-1.5">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><rect x="4" y="4" width="16" height="16" rx="2" /><rect x="9" y="9" width="6" height="6" /></svg>
                <span>Raspberry Pi 4</span>
              </div>
              <span style={{ color: 'var(--surface-3)' }}>·</span>
              <span>LCD 7" · USB-C</span>
              <span style={{ color: 'var(--surface-3)' }}>·</span>
              <div className="flex items-center gap-1.5">
                <span className="w-1 h-1 rounded-full" style={{ background: connected ? 'var(--success)' : 'var(--error)' }} />
                <span>{connected ? '1.2ms' : 'offline'}</span>
              </div>
            </div>
          </div>

          {/* Suggestions */}
          <div className="px-8 py-1.5 shrink-0">
            <div className="flex gap-2 overflow-x-auto pb-0.5" style={{ scrollbarWidth: 'none' }}>
              {SUGGESTIONS.map((s, i) => (
                <button
                  key={i}
                  onClick={() => handleQuickAction(s.quickAction)}
                  disabled={isGenerating}
                  className="suggestion-chip flex items-center gap-2 px-3.5 py-2 rounded-xl border whitespace-nowrap shrink-0 text-left"
                  style={{ background: 'var(--surface-1)', borderColor: 'var(--border)' }}
                >
                  <span className="text-sm">{s.icon}</span>
                  <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>{s.text}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Plugin Badges */}
          <div className="flex items-center gap-5 px-8 py-1 shrink-0">
            <span className="text-[10px] font-medium uppercase tracking-widest shrink-0" style={{ color: 'var(--text-disabled)' }}>Plugins</span>
            <div className="flex gap-1.5 flex-wrap">
              {PLUGINS.map((p, i) => (
                <div key={i} className="flex items-center gap-1.5 px-2 py-0.5 rounded-md border text-[11px]" style={{ background: 'rgba(255,255,255,0.02)', borderColor: 'var(--border)', color: 'var(--text-tertiary)' }}>
                  <span className={`w-1.5 h-1.5 rounded-full ${p.color}`} />
                  {p.name}
                </div>
              ))}
            </div>
          </div>

          {/* Footer */}
          <footer className="py-1.5 px-6 text-center text-[11px] border-t mt-auto shrink-0" style={{ borderColor: 'var(--border)', color: 'var(--text-disabled)', background: 'var(--bg)' }}>
            Nexus - TCC
          </footer>
        </div>
      </div>
    </>
  )
}

// ============================================================
// Device Widget Renderer — renders inside the device preview
// ============================================================
function DeviceWidget({ widget }: { widget: WidgetData }) {
  switch (widget.type) {
    case 'timer':
      return <TimerWidgetPreview widget={widget} />
    case 'stat':
      return <StatWidgetPreview widget={widget} />
    case 'text':
      return <SystemStatsPreview widget={widget} />
    case 'slider':
      return <SliderWidgetPreview widget={widget} />
    case 'media_player':
      return <MediaPlayerPreview widget={widget} />
    default:
      return (
        <div className="rounded-xl p-3 border" style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.04)' }}>
          <span className="text-[11px]" style={{ color: 'var(--text-tertiary)' }}>{widget.label || widget.type}</span>
        </div>
      )
  }
}

// ============================================================
// Timer Widget — Circular arc progress
// ============================================================
function TimerWidgetPreview({ widget }: { widget: WidgetData }) {
  const circumference = 2 * Math.PI * 34
  const pct = widget.duration > 0 ? widget.remaining / widget.duration : 0
  const offset = circumference * (1 - pct)
  const mins = Math.floor((widget.remaining || 0) / 60)
  const secs = (widget.remaining || 0) % 60

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(245, 158, 11, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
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
// Stat Widget — HTTP Monitor live value
// ============================================================
function StatWidgetPreview({ widget }: { widget: WidgetData }) {
  const isLoading = widget.value === '--'

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col relative overflow-hidden"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(34, 211, 238, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      {/* Live indicator */}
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
// System Stats Preview — CPU/RAM text widget
// ============================================================
function SystemStatsPreview({ widget }: { widget: WidgetData }) {
  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col col-span-2"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(59, 130, 246, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--cpu-blue)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="4" y="4" width="16" height="16" rx="2" /><rect x="9" y="9" width="6" height="6" />
          <line x1="9" y1="2" x2="9" y2="4" /><line x1="15" y1="2" x2="15" y2="4" />
          <line x1="9" y1="20" x2="9" y2="22" /><line x1="15" y1="20" x2="15" y2="22" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label || 'System Monitor'}</span>
      </div>
      <pre className="text-[10px] leading-relaxed whitespace-pre-wrap" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
        {widget.content}
      </pre>
    </div>
  )
}

// ============================================================
// Slider Widget — Media control style
// ============================================================
function SliderWidgetPreview({ widget }: { widget: WidgetData }) {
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
      <div className="flex items-center gap-2">
        <div className="flex-1 h-1 rounded-full overflow-hidden" style={{ background: 'var(--surface-3)' }}>
          <div className="h-full rounded-full" style={{ width: `${pct}%`, background: 'var(--spotify-green)' }} />
        </div>
        <span className="text-xs font-medium" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>{widget.value}</span>
      </div>
    </div>
  )
}

// ============================================================
// Media Player Widget — Full Spotify-style preview (SMTC)
// ============================================================
function MediaPlayerPreview({ widget }: { widget: WidgetData }) {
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
            {/* Live dot */}
            <span className="relative flex h-1.5 w-1.5 ml-auto">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75" style={{ background: widget.playing ? 'var(--spotify-green)' : 'var(--text-disabled)' }} />
              <span className="relative inline-flex rounded-full h-1.5 w-1.5" style={{ background: widget.playing ? 'var(--spotify-green)' : 'var(--text-disabled)' }} />
            </span>
          </div>

          <span className="text-[13px] font-medium truncate" style={{ color: 'var(--text-primary)', lineHeight: 1.3 }}>
            {widget.title || 'Nenhuma mídia'}
          </span>
          {widget.artist && (
            <span className="text-[11px] truncate" style={{ color: 'var(--text-tertiary)' }}>{widget.artist}</span>
          )}
          {widget.album && (
            <span className="text-[10px] truncate" style={{ color: 'var(--text-disabled)' }}>{widget.album}</span>
          )}

          {/* Playback Controls */}
          <div className="flex items-center gap-1.5 mt-1">
            {/* Previous */}
            <button className="p-1 rounded-md transition-colors hover:bg-white/5" style={{ color: 'var(--text-tertiary)' }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z" /></svg>
            </button>
            {/* Play/Pause */}
            <button className="w-[30px] h-[30px] rounded-full flex items-center justify-center transition-colors hover:brightness-110"
              style={{ background: 'var(--spotify-green-dim)', color: 'var(--spotify-green)' }}>
              {widget.playing ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1" /><rect x="14" y="4" width="4" height="16" rx="1" /></svg>
              ) : (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21" /></svg>
              )}
            </button>
            {/* Next */}
            <button className="p-1 rounded-md transition-colors hover:bg-white/5" style={{ color: 'var(--text-tertiary)' }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z" /></svg>
            </button>

            {/* Volume mini */}
            <div className="flex items-center gap-1.5 ml-auto">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--text-disabled)" strokeWidth="1.5">
                <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
              </svg>
              <div className="w-14 h-1 rounded-full overflow-hidden" style={{ background: 'var(--surface-3)' }}>
                <div className="h-full rounded-full" style={{ width: `${volumePct}%`, background: 'var(--text-tertiary)' }} />
              </div>
              <span className="text-[9px] w-5 text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>{volumePct}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Progress bar */}
      <div className="flex items-center gap-2 px-3 pb-2.5">
        <span className="text-[10px] w-8 text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
          {fmtTime(widget.position_s)}
        </span>
        <div className="flex-1 h-[3px] rounded-full overflow-hidden relative" style={{ background: 'var(--surface-3)' }}>
          <div className="h-full rounded-full transition-[width] duration-1000 linear relative" style={{ width: `${progressPct}%`, background: 'var(--spotify-green)' }}>
            <span className="absolute right-[-3px] top-1/2 -translate-y-1/2 w-[7px] h-[7px] rounded-full opacity-0 group-hover:opacity-100 transition-opacity" style={{ background: 'var(--spotify-green)' }} />
          </div>
        </div>
        <span className="text-[10px] w-8" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
          {fmtTime(widget.duration_s)}
        </span>
      </div>
    </div>
  )
}
