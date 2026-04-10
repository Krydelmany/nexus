import type { RefObject } from 'react'
import type { ChatMessage } from '../../types/desktop'

type ChatPanelProps = {
  connected: boolean
  chatHistory: ChatMessage[]
  isGenerating: boolean
  hasPending: boolean
  promptInput: string
  setPromptInput: (value: string) => void
  handleSend: () => Promise<void>
  clearChatHistory: () => void
  chatEndRef: RefObject<HTMLDivElement | null>
}

export function ChatPanel({
  connected,
  chatHistory,
  isGenerating,
  hasPending,
  promptInput,
  setPromptInput,
  handleSend,
  clearChatHistory,
  chatEndRef,
}: ChatPanelProps) {
  return (
    <div className="w-[44%] min-w-[400px] flex flex-col border-r" style={{ borderColor: 'var(--border)' }}>
      <div className="px-6 py-3.5 flex items-center gap-2.5 border-b shrink-0" style={{ borderColor: 'var(--border)' }}>
        <span className="w-2 h-2 rounded-full animate-pulse-glow" style={{ background: 'var(--accent)' }} />
        <span className="text-[15px] font-medium" style={{ color: 'var(--text-primary)' }}>Nexus AI</span>
        <span className="text-xs ml-auto" style={{ color: 'var(--text-tertiary)' }}>
          {connected ? 'Online' : 'Offline'}
        </span>
        {chatHistory.length > 0 && (
          <button
            onClick={clearChatHistory}
            className="text-[10px] px-2 py-0.5 rounded border hover:text-red-400 hover:border-red-500 transition-colors"
            style={{ color: 'var(--text-disabled)', borderColor: 'var(--border)' }}
          >
            Limpar
          </button>
        )}
      </div>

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

      <div className="px-6 py-3 border-t shrink-0" style={{ borderColor: 'var(--border)' }}>
        {hasPending && (
          <p className="text-[11px] mb-2 text-center" style={{ color: 'var(--text-tertiary)' }}>
            Aprove ou rejeite a ação pendente antes de continuar.
          </p>
        )}
        <div className="flex items-center gap-3 rounded-xl px-4 py-1 border chat-input-ring" style={{ background: 'var(--surface-2)', borderColor: 'var(--border)' }}>
          <input
            type="text"
            placeholder={hasPending ? 'Aguardando aprovação...' : 'Descreva o que deseja configurar...'}
            className="flex-1 bg-transparent border-none outline-none text-sm py-2"
            style={{ color: 'var(--text-primary)', fontFamily: 'var(--font-sans)' }}
            value={promptInput}
            onChange={e => setPromptInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !e.nativeEvent.isComposing && handleSend()}
            disabled={hasPending}
          />
          <button
            onClick={handleSend}
            disabled={isGenerating || hasPending || !promptInput.trim()}
            className="w-9 h-9 flex items-center justify-center rounded-lg shrink-0 transition-colors hover:translate-x-0.5"
            style={{ color: (promptInput.trim() && !hasPending) ? 'var(--accent)' : 'var(--text-tertiary)' }}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="5" y1="12" x2="19" y2="12" />
              <polyline points="12 5 19 12 12 19" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  )
}