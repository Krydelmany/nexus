import { useState, useEffect } from 'react'
import { io, Socket } from 'socket.io-client'
import './index.css'



type PendingWidget = {
  id: string
  actionName: string
  layoutUpdate: any
  timestamp: string
}

type ChatMessage = {
  role: 'user' | 'model'
  content: string
  isError?: boolean
}

export default function App() {
  const [status, setStatus] = useState('Desconectado')
  const [promptInput, setPromptInput] = useState('')
  const [isGenerating, setIsGenerating] = useState(false)
  const [pendingActions, setPendingActions] = useState<PendingWidget[]>([])
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([])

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

  const handleGenerateLayout = async () => {
    if (!promptInput.trim() || isGenerating) return;
    const userMsg = promptInput.trim();
    setPromptInput('');
    
    const updatedHistory = [...chatHistory, { role: 'user' as const, content: userMsg }];
    setChatHistory(updatedHistory);
    setIsGenerating(true);

    try {
      // Limiting context window to last 20 messages, EXCLUDING error messages
      const cleanHistory = updatedHistory
        .filter(msg => !msg.isError)
        .slice(-20);
      
      const res = await fetch('http://localhost:8000/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ history: cleanHistory.map(({role, content}) => ({role, content})) })
      });
      
      if (res.ok) {
        const actionData = await res.json();
        if (actionData.error) {
          setChatHistory(prev => [...prev, { role: 'model' as const, content: `⚠️ ${actionData.error}`, isError: true }]);
        } else {
          if (actionData.text_response) {
            setChatHistory(prev => [...prev, { role: 'model' as const, content: actionData.text_response }]);
          }
          
          if (actionData.generated_widget) {
            // If the AI returned a widget but no text, inject a synthetic message
            // so the model knows what it already did (prevents consecutive user messages)
            if (!actionData.text_response) {
              const w = actionData.generated_widget;
              let autoMsg = `✅ Widget gerado: ${w.label || w.type}`;
              if (w.type === 'timer') autoMsg = `✅ Timer criado: ${w.label} (${w.duration}s, modo ${w.mode})`;
              else if (w.type === 'text' && actionData.plugin_namespace === 'system_stats') autoMsg = `✅ Monitor de sistema gerado.`;
              else if (w.type === 'slider') autoMsg = `✅ Controle gerado: ${w.label}`;
              else if (w.type === 'stat') autoMsg = `✅ Monitor HTTP criado: ${w.label} (atualiza a cada ${w.interval}s)`;
              setChatHistory(prev => [...prev, { role: 'model' as const, content: autoMsg }]);
            }
            const newLayout = {
              version: "1.0",
              layout: {
                columns: 2,
                widgets: [actionData.generated_widget]
              }
            };
            
            let summary = `Ação: ${actionData.plugin_namespace}.${actionData.action}`;
            const w = actionData.generated_widget;
            if (actionData.plugin_namespace === 'timer' && w) {
               summary = `Timer de ${w.duration || 0}s — modo ${w.mode || 'countdown'}`;
            } else if (actionData.plugin_namespace === 'system_stats') {
               summary = 'Monitor de Performance do Sistema (CPU/RAM)';
            } else if (actionData.plugin_namespace === 'media') {
               const widgetLabel = w?.label || actionData.action;
               summary = `Controle de Mídia — ${widgetLabel}`;
            } else if (actionData.plugin_namespace === 'http_monitor' && w) {
               summary = `📡 Monitor HTTP — ${w.label} (a cada ${w.interval}s)`;
            } else if (w) {
               summary = `Widget: ${w.label || w.type || 'desconhecido'}`;
            }
            
            setPendingActions(prev => [{
              id: String(Date.now()),
              actionName: summary,
              layoutUpdate: newLayout,
              timestamp: new Date().toISOString()
            }, ...prev]);
          }
        }
      } else {
        setChatHistory(prev => [...prev, { role: 'model' as const, content: '⚠️ Falha na comunicação com o servidor.', isError: true }]);
      }
    } catch (e: any) {
      setChatHistory(prev => [...prev, { role: 'model' as const, content: `⚠️ Erro de conexão: ${e.message}`, isError: true }]);
    } finally {
      setIsGenerating(false);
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
                console.log(`Layout aprovado e enviado para o Device!`)
            }
        } catch (e) {
            console.error("Failed to push update", e)
        }
    }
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

        {/* Chat de IA */}
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col h-[700px]">
          <h2 className="text-xl font-semibold mb-2">Assistente Nexus AI</h2>
          <div className="flex justify-between items-center mb-4">
            <p className="text-sm text-slate-400">Converse com a inteligência artificial para criar e gerenciar widgets.</p>
            {chatHistory.length > 0 && (
              <button
                onClick={() => setChatHistory([])}
                className="text-xs text-slate-500 hover:text-rose-400 transition-colors px-2 py-1 rounded border border-slate-700 hover:border-rose-500"
              >
                Limpar Chat
              </button>
            )}
          </div>

          <div className="flex-1 overflow-y-auto mb-4 border border-slate-800 rounded-xl p-4 space-y-4 bg-slate-950/50">
            {chatHistory.length === 0 && (
                <div className="text-slate-500 text-sm text-center italic py-4">Nenhuma mensagem ainda. Como posso ajudar a construir sua interface hoje?</div>
            )}
            {chatHistory.map((msg, idx) => (
              <div key={idx} className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}>
                <span className="text-xs text-slate-500 mb-1 px-1">{msg.role === 'user' ? 'Você' : 'Nexus AI'}</span>
                <div className={`px-4 py-2 rounded-2xl max-w-[85%] text-sm ${
                  msg.isError
                    ? 'bg-rose-900/40 text-rose-300 border border-rose-800 rounded-bl-none'
                    : msg.role === 'user' 
                      ? 'bg-purple-600 text-white rounded-br-none' 
                      : 'bg-slate-800 text-slate-200 border border-slate-700 rounded-bl-none'
                }`}>
                  {msg.content}
                </div>
              </div>
            ))}
            {isGenerating && (
              <div className="flex flex-col items-start">
                 <span className="text-xs text-slate-500 mb-1 px-1">Nexus AI</span>
                 <div className="px-4 py-2 rounded-2xl bg-slate-800 border border-slate-700 rounded-bl-none flex items-center gap-2 text-slate-400 text-sm">
                   <div className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-pulse"></div>
                   <div className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-pulse delay-75"></div>
                   <div className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-pulse delay-150"></div>
                 </div>
              </div>
            )}
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              placeholder="Ex: Crie um timer..."
              className="flex-1 bg-slate-950 border border-slate-700 rounded-xl px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-purple-500 transition-all text-white placeholder-slate-600"
              value={promptInput}
              onChange={e => setPromptInput(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleGenerateLayout()}
            />
            <button
              onClick={handleGenerateLayout}
              disabled={isGenerating || !promptInput.trim()}
              className={`px-6 font-semibold rounded-xl transition-all shadow-md focus:ring-4 text-white
                ${isGenerating || !promptInput.trim() ? 'bg-purple-800 cursor-not-allowed opacity-50' : 'bg-purple-600 hover:bg-purple-500 focus:ring-purple-500/50'}
              `}
            >
              Enviar
            </button>
          </div>
        </section>

        {/* Painel de Aprovação de Ações */}
        <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col h-[700px]">
          <div className="flex justify-between items-center mb-6">
            <h2 className="text-xl font-semibold flex items-center gap-2">
              Ações Geradas & Pendentes
              {pendingActions.length > 0 && <span className="bg-rose-500 text-white text-xs px-2 py-1 rounded-full">{pendingActions.length}</span>}
            </h2>
          </div>

          <div className="space-y-4 flex-1 overflow-y-auto pr-2">
            {pendingActions.length === 0 ? (
              <div className="text-slate-500 italic text-center py-12 border border-dashed border-slate-700 rounded-xl">
                Nenhuma ação aguardando revisão.
              </div>
            ) : (
              pendingActions.map(action => (
                <div key={action.id} className="bg-slate-800 border-l-4 border-amber-500 p-5 rounded-lg flex flex-col shadow-sm">
                  <div className="flex justify-between mb-2">
                    <span className="font-semibold text-amber-300 text-lg">{action.actionName}</span>
                    <span className="text-xs text-slate-500 mt-1">{new Date(action.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <pre className="text-[10px] text-slate-400 bg-slate-950 p-3 rounded mb-4 overflow-x-auto border border-slate-800 max-h-40">
                    {JSON.stringify(action.layoutUpdate.layout.widgets[0], null, 2)}
                  </pre>
                  <div className="flex gap-2 mt-auto">
                    <button
                       onClick={() => approveAction(action.id, true)}
                       className="flex-1 bg-emerald-600 hover:bg-emerald-500 text-white py-2.5 rounded-lg text-sm font-medium transition-colors"
                     >
                       ✓ Aprovar para Tela
                     </button>
                     <button
                       onClick={() => approveAction(action.id, false)}
                       className="flex-1 bg-rose-600 hover:bg-rose-500 text-white py-2.5 rounded-lg text-sm font-medium transition-colors"
                     >
                       ✕ Descartar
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
