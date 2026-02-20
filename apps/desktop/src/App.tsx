import { useState, useEffect } from 'react'
import { io, Socket } from 'socket.io-client'
import './index.css'

const INITIAL_MOCK_SCHEMA = `{
  "version": "1.0",
  "layout": {
    "columns": 2,
    "widgets": [
      {
        "type": "button",
        "id": "btn-test",
        "label": "Testar Execução Sandbox",
        "icon": "🚀",
        "action": { "command": "system.echo", "args": { "msg": "Hello do Device" } }
      },
      {
        "type": "slider",
        "id": "sld-vol",
        "label": "Controle Mockado",
        "min": 0,
        "max": 100,
        "value": 50,
        "action": { "command": "volume.set" }
      }
    ]
  }
}`

type PendingAction = {
  id: string
  command: string
  args: any
  timestamp: string
}

export default function App() {
  const [status, setStatus] = useState('Desconectado')
  const [jsonInput, setJsonInput] = useState(INITIAL_MOCK_SCHEMA)
  const [promptInput, setPromptInput] = useState('')
  const [isGenerating, setIsGenerating] = useState(false)
  const [pendingActions, setPendingActions] = useState<PendingAction[]>([
    { id: '1', command: 'mock.action', args: { target: 'system' }, timestamp: new Date().toISOString() }
  ])

  useEffect(() => {
    const s = io('http://localhost:8000')

    s.on('connect', () => {
      setStatus('Conectado ao Core (Control Center)')
      s.emit('register', { type: 'desktop' })
    })

    s.on('disconnect', () => {
      setStatus('Desconectado do Core')
    })

    return () => {
      s.disconnect()
    }
  }, [])

  const handleUpdateConfig = async () => {
    try {
      const parsed = JSON.parse(jsonInput)
      // Call the REST endpoint to broadcast to devices
      const res = await fetch('http://localhost:8000/api/update_config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(parsed)
      })
      if (res.ok) {
        alert('Configuração enviada aos dispositivos!')
      } else {
        alert('Falha ao enviar configuração ao Core.')
      }
    } catch (e: any) {
      console.error("Fetch Error:", e)
      alert(`Erro ao comunicar com o Core: ${e.message ? e.message : 'Verifique se o backend está rodando em http://localhost:8000'}`)
    }
  }

  const handleGenerateLayout = async () => {
    if (!promptInput.trim()) return;
    setIsGenerating(true);

    try {
      const res = await fetch('http://localhost:8000/api/generate_layout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: promptInput })
      })
      if (res.ok) {
        const layoutData = await res.json()
        if (layoutData.error) {
          alert(`Erro da API: ${layoutData.error}`)
        } else {
          setJsonInput(JSON.stringify(layoutData, null, 2))
          alert('Layout gerado com sucesso! Revise o JSON abaixo e envie para a tela.')
        }
      } else {
        alert('Falha ao gerar o layout no Core.')
      }
    } catch (e: any) {
      console.error("Fetch Error:", e)
      alert(`Erro de comunicação com Core: ${e.message}`)
    } finally {
      setIsGenerating(false)
    }
  }

  const approveAction = (id: string, approved: boolean) => {
    setPendingActions(prev => prev.filter(a => a.id !== id))
    // Here we would emit to backend 'approve_action' -> triggers the python generic plugin
    console.log(`Action ${id} ${approved ? 'Approved' : 'Rejected'}`)
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-200 p-8 font-sans">
      <header className="flex justify-between items-center mb-8 border-b border-slate-800 pb-4">
        <div>
          <h1 className="text-3xl font-bold text-white tracking-tight">Nexus Control Center</h1>
          <p className="text-slate-400 text-sm mt-1">Gerenciamento de Interface Adaptativa</p>
        </div>
        <div className={`px-4 py-2 rounded-full text-sm font-semibold ${status.includes('Conectado') ? 'bg-emerald-500/20 text-emerald-400' : 'bg-rose-500/20 text-rose-400'}`}>
          {status}
        </div>
      </header>

      <main className="grid grid-cols-1 lg:grid-cols-2 gap-8">

        {/* Editor Central e IA */}
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col">
          <h2 className="text-xl font-semibold mb-2">Editor Flexível de Layout</h2>
          <p className="text-sm text-slate-400 mb-4">Gere a interface via Inteligência Artificial ou edite o JSON manualmente.</p>

          <div className="flex gap-2 mb-4">
            <input
              type="text"
              placeholder="Ex: Crie um controle de som ambiente com play e volume..."
              className="flex-1 bg-slate-950 border border-slate-700 rounded-xl px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-purple-500 transition-all text-white placeholder-slate-600"
              value={promptInput}
              onChange={e => setPromptInput(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleGenerateLayout()}
            />
            <button
              onClick={handleGenerateLayout}
              disabled={isGenerating}
              className={`px-6 font-semibold rounded-xl transition-all shadow-md focus:ring-4 text-white
                ${isGenerating ? 'bg-purple-800 cursor-not-allowed' : 'bg-purple-600 hover:bg-purple-500 focus:ring-purple-500/50'}
              `}
            >
              {isGenerating ? 'Gerando...' : '✨ Gerar por IA'}
            </button>
          </div>

          <textarea
            className="flex-1 w-full bg-slate-950 border border-slate-700 rounded-xl p-4 font-mono text-sm text-emerald-300 mb-4 resize-none focus:outline-none focus:ring-2 focus:ring-blue-500 min-h-[300px]"
            value={jsonInput}
            onChange={e => setJsonInput(e.target.value)}
          />

          <button
            onClick={handleUpdateConfig}
            className="w-full py-3 bg-blue-600 hover:bg-blue-500 text-white font-semibold rounded-xl transition-all shadow-md focus:ring-4 focus:ring-blue-500/50"
          >
            Aprovar e Enviar Tela
          </button>
        </section>

        {/* Painel de Aprovação de Ações */}
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col">
          <div className="flex justify-between items-center mb-6">
            <h2 className="text-xl font-semibold flex items-center gap-2">
              Ações Pendentes
              {pendingActions.length > 0 && <span className="bg-rose-500 text-white text-xs px-2 py-1 rounded-full">{pendingActions.length}</span>}
            </h2>
          </div>

          <div className="space-y-4 flex-1 overflow-y-auto">
            {pendingActions.length === 0 ? (
              <div className="text-slate-500 italic text-center py-12 border border-dashed border-slate-700 rounded-xl">
                Nenhuma ação aguardando revisão.
              </div>
            ) : (
              pendingActions.map(action => (
                <div key={action.id} className="bg-slate-800 border-l-4 border-amber-500 p-4 rounded-lg flex flex-col shadow-sm">
                  <div className="flex justify-between mb-2">
                    <span className="font-mono text-amber-400 text-sm">{action.command}</span>
                    <span className="text-xs text-slate-500">{new Date(action.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <pre className="text-xs text-slate-300 bg-slate-900 p-2 rounded mb-4 overflow-x-auto">
                    {JSON.stringify(action.args, null, 2)}
                  </pre>
                  <div className="flex gap-2 mt-auto">
                    <button
                      onClick={() => approveAction(action.id, true)}
                      className="flex-1 bg-emerald-600 hover:bg-emerald-500 text-white py-2 rounded-lg text-sm font-medium transition-colors"
                    >
                      ✓ Aprovar
                    </button>
                    <button
                      onClick={() => approveAction(action.id, false)}
                      className="flex-1 bg-rose-600 hover:bg-rose-500 text-white py-2 rounded-lg text-sm font-medium transition-colors"
                    >
                      ✕ Rejeitar
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

      </main>
    </div>
  )
}
