import type { RefObject } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import type { ChatMessage, PendingWidget, QuickAction } from '../../types/desktop'
import { SUGGESTIONS } from '../../types/desktop'

type ChatPanelProps = {
  connected: boolean
  chatHistory: ChatMessage[]
  isGenerating: boolean
  promptInput: string
  setPromptInput: (value: string) => void
  handleSend: () => Promise<void>
  clearChatHistory: () => void
  chatEndRef: RefObject<HTMLDivElement | null>
  handleQuickAction: (qa: QuickAction) => Promise<void>
  pendingActions: PendingWidget[]
  approveAction: (id: string, approved: boolean) => Promise<void>
}

// SVG icons for each suggestion (12×12 viewBox 0 0 24 24)
const SUGGESTION_ICONS: Record<string, React.ReactNode> = {
  '🎵': (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M9 18V5l12-2v13" />
      <circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
    </svg>
  ),
  '⏱': (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="10" />
      <polyline points="12 6 12 12 16 14" />
    </svg>
  ),
  '📊': (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="2" y="2" width="6" height="6" rx="1" /><rect x="10" y="2" width="6" height="6" rx="1" />
      <rect x="2" y="10" width="6" height="6" rx="1" /><rect x="10" y="10" width="6" height="6" rx="1" />
    </svg>
  ),
  '₿': (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 2v20M8 6h6a3 3 0 010 6H8v-6zM8 12h7a3 3 0 010 6H8v-6z" />
    </svg>
  ),
  '🌡': (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 14.76V3.5a2.5 2.5 0 00-5 0v11.26a4.5 4.5 0 105 0z" />
    </svg>
  ),
  '💱': (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="12" y1="2" x2="12" y2="6" /><line x1="12" y1="18" x2="12" y2="22" />
      <path d="M8 6h5a3 3 0 010 6H8" /><line x1="8" y1="12" x2="15" y2="12" />
    </svg>
  ),
}

export function ChatPanel({
  connected,
  chatHistory,
  isGenerating,
  promptInput,
  setPromptInput,
  handleSend,
  clearChatHistory,
  chatEndRef,
  handleQuickAction,
  pendingActions,
  approveAction,
}: ChatPanelProps) {
  const { T } = useTheme()

  return (
    <div style={{
      flex: 1,
      minWidth: 0,
      display: 'flex',
      flexDirection: 'column',
      overflow: 'hidden',
      borderRight: `1px solid ${T.border}`,
    }}>
      {/* Header */}
      <div style={{ padding: '20px 24px 0', flexShrink: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
          <div>

            <h1 style={{ fontFamily: T.sans, fontSize: 22, fontWeight: 600, color: T.t1, letterSpacing: '-0.02em' }}>
              Configurar Dispositivo
            </h1>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {chatHistory.length > 0 && (
              <button
                onClick={clearChatHistory}
                style={{
                  padding: '4px 8px',
                  borderRadius: 6,
                  background: 'transparent',
                  border: `1px solid ${T.border}`,
                  fontFamily: T.mono,
                  fontSize: 9,
                  color: T.t4,
                  cursor: 'pointer',
                  letterSpacing: '0.05em',
                }}
              >
                LIMPAR
              </button>
            )}
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              background: T.s3,
              border: `1px solid ${T.border}`,
              borderRadius: 8,
              padding: '6px 10px',
              boxShadow: T.shadow,
            }}>
              <div style={{
                width: 6,
                height: 6,
                borderRadius: '50%',
                background: connected ? T.violet2 : T.rose,
                boxShadow: `0 0 8px ${connected ? T.violet2 : T.rose}`,
                animation: connected ? 'pulseV 2s ease-in-out infinite' : undefined,
              }} />
              <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t3, letterSpacing: '0.08em' }}>
                GEMINI 2.5
              </span>
            </div>
          </div>
        </div>
        <div style={{ height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)` }} />
      </div>

      {/* Messages */}
      <div
        className="nscroll"
        style={{
          flex: 1,
          overflowY: 'auto',
          padding: '20px 24px',
          display: 'flex',
          flexDirection: 'column',
          gap: 14,
        }}
      >
        {chatHistory.length === 0 && !isGenerating && (
          <div style={{
            padding: '4px 12px',
            borderLeft: `2px solid ${T.border}`,
            fontFamily: T.mono,
            fontSize: 10,
            color: T.t3,
            lineHeight: 1.6,
          }}>
            Sistema inicializado. Nexus Core ativo em localhost:8000. Descreva o que deseja configurar no dispositivo.
          </div>
        )}

        {chatHistory.map((m, i) => (
          <div
            key={i}
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: 6,
              alignItems: m.role === 'user' ? 'flex-end' : 'flex-start',
              maxWidth: '82%',
              alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
              animation: 'msgIn 0.3s cubic-bezier(0.16,1,0.3,1) both',
              animationDelay: `${i * 0.02}s`,
            }}
          >
            {/* Sender label */}
            {m.role === 'model' && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 2, marginBottom: 2 }}>
                <NexusLogo size={12} color={T.violet2} />
                <span style={{ fontFamily: T.mono, fontSize: 10, color: T.t3, letterSpacing: '0.14em' }}>NEXUS CORE</span>
              </div>
            )}
            {m.role === 'user' && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginRight: 2, marginBottom: 2 }}>
                <span style={{ fontFamily: T.mono, fontSize: 10, color: T.t4, letterSpacing: '0.14em' }}>USER // ROOT</span>
              </div>
            )}

            {/* Message body */}
            {m.role === 'user' ? (
              <div style={{
                padding: '10px 14px',
                borderRadius: '14px 4px 14px 14px',
                background: T.s4,
                border: `1px solid ${T.border}`,
                fontFamily: T.sans,
                fontSize: 13,
                color: T.t1,
                lineHeight: 1.5,
                boxShadow: T.shadow,
              }}>
                {m.content}
              </div>

            ) : m.isError ? (
              <div style={{ fontFamily: T.sans, fontSize: 14, color: T.rose, lineHeight: 1.6 }}>
                {m.content}
              </div>

            ) : m.type === 'widget' ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div style={{ fontFamily: T.sans, fontSize: 14, color: T.t1, lineHeight: 1.6 }}>
                  {m.content}
                </div>
                {m.pendingId && pendingActions.some(p => p.id === m.pendingId) ? (
                  // Pending approval card — violet shimmer
                  <div style={{
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 10,
                    background: T.violetG,
                    border: `1px solid ${T.borderV}`,
                    borderLeft: `3px solid ${T.violet2}`,
                    borderRadius: '4px 8px 8px 4px',
                    padding: '12px 14px',
                  }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div style={{
                        width: 6, height: 6, borderRadius: '50%',
                        background: T.amber,
                        boxShadow: `0 0 6px ${T.amber}`,
                        animation: 'pulseA 1.5s ease-in-out infinite',
                        flexShrink: 0,
                      }} />
                      <div style={{ flex: 1 }}>
                        <div style={{ fontFamily: T.mono, fontSize: 8, color: T.t4, letterSpacing: '0.15em', marginBottom: 2 }}>
                          AGUARDANDO APROVAÇÃO
                        </div>
                        <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t1, fontWeight: 600 }}>
                          {m.widgetName || m.content}
                        </div>
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        onClick={() => approveAction(m.pendingId!, true)}
                        style={{
                          flex: 1, padding: '7px', borderRadius: 7,
                          background: T.greenG, border: `1px solid ${T.green}33`,
                          color: T.green, fontFamily: T.sans, fontSize: 12, fontWeight: 600,
                          cursor: 'pointer',
                        }}
                      >
                        ✓ Aprovar
                      </button>
                      <button
                        onClick={() => approveAction(m.pendingId!, false)}
                        style={{
                          padding: '7px 12px', borderRadius: 7,
                          background: 'transparent', border: `1px solid ${T.border}`,
                          color: T.t3, fontFamily: T.sans, fontSize: 12,
                          cursor: 'pointer',
                        }}
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                ) : m.pendingId ? (
                  // Resolved — show green processed state
                  <div style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 8,
                    background: T.greenG,
                    border: `1px solid ${T.green}33`,
                    borderRadius: 8,
                    padding: '8px 14px',
                  }}>
                    <div style={{ width: 5, height: 5, borderRadius: '50%', background: T.green, flexShrink: 0 }} />
                    <div style={{ fontFamily: T.mono, fontSize: 9, color: T.green, letterSpacing: '0.12em' }}>
                      WIDGET PROCESSADO
                    </div>
                    <div style={{ fontFamily: T.sans, fontSize: 12, color: T.t2 }}>{m.widgetName}</div>
                  </div>
                ) : (
                  // Auto-approved or no pendingId
                  <div style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 12,
                    background: 'transparent',
                    border: `1px solid ${T.border}`,
                    borderLeft: `3px solid ${T.violet2}`,
                    borderRadius: '4px 8px 8px 4px',
                    padding: '10px 16px',
                  }}>
                    <div style={{
                      width: 6, height: 6, borderRadius: '50%',
                      background: T.amber,
                      boxShadow: `0 0 6px ${T.amber}`,
                      animation: 'pulseA 1.5s ease-in-out infinite',
                      flexShrink: 0,
                    }} />
                    <div>
                      <div style={{ fontFamily: T.mono, fontSize: 8, color: T.t4, letterSpacing: '0.15em', marginBottom: 2 }}>
                        AÇÃO PENDENTE
                      </div>
                      <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t1, fontWeight: 600 }}>
                        {m.widgetName || m.content}
                      </div>
                    </div>
                    <div style={{
                      marginLeft: 12, padding: '4px 8px',
                      background: T.s2, borderRadius: 4, border: `1px solid ${T.border}`,
                      fontFamily: T.mono, fontSize: 9, color: T.t3,
                    }}>
                      AGUARDANDO
                    </div>
                  </div>
                )}
              </div>

            ) : m.type === 'system' ? (
              <div style={{
                padding: '4px 12px',
                borderLeft: `2px solid ${T.border}`,
                fontFamily: T.mono,
                fontSize: 10,
                color: T.t3,
                lineHeight: 1.6,
              }}>
                {m.content}
              </div>

            ) : (
              <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t2, lineHeight: 1.6 }}>
                {(() => {
                  const txt = m.content;
                  if (txt.startsWith('✅')) {
                    return (
                      <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.green} strokeOpacity="0.7" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                          <path d="M20 6L9 17l-5-5" strokeDasharray="20" strokeDashoffset="20" style={{ animation: 'drawStroke 0.35s ease forwards' }} />
                        </svg>
                        <span style={{ color: T.t3 }}>{txt.replace('✅', '').trim()}</span>
                      </span>
                    )
                  }
                  if (txt.startsWith('⚠️')) {
                    return (
                      <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.amber} strokeOpacity="0.6" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                          <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
                          <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
                        </svg>
                        <span style={{ color: T.t3 }}>{txt.replace('⚠️', '').trim()}</span>
                      </span>
                    )
                  }
                  if (txt.startsWith('ℹ️') || txt.startsWith('ℹ')) {
                    return (
                      <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.t4} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                          <circle cx="12" cy="12" r="10" />
                          <line x1="12" y1="16" x2="12" y2="12" /><line x1="12" y1="8" x2="12.01" y2="8" />
                        </svg>
                        <span style={{ color: T.t4 }}>{txt.replace('ℹ️', '').replace('ℹ', '').trim()}</span>
                      </span>
                    )
                  }
                  if (txt.startsWith('✕') || txt.startsWith('✏')) {
                    return (
                      <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.t4} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                          <polyline points="20 6 9 17 4 12" />
                        </svg>
                        <span style={{ color: T.t3 }}>{txt.replace(/^[✕✏]\s*/, '').trim()}</span>
                      </span>
                    )
                  }
                  return txt;
                })()}
              </div>
            )}
          </div>
        ))}

        {/* Loading state */}
        {isGenerating && (
          <div style={{
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
            alignSelf: 'flex-start',
            animation: 'msgIn 0.3s ease both',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 2 }}>
              <NexusLogo size={12} color={T.violet2} thinking />
              <span style={{
                fontFamily: T.mono,
                fontSize: 10,
                color: T.violet2,
                letterSpacing: '0.14em',
                animation: 'thinkingLabel 1.4s ease-in-out infinite',
              }}>
                PROCESSANDO
              </span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 2, width: 220 }}>
              <div style={{ height: 10, background: T.s3, borderRadius: 4, animation: 'pulseA 1.5s infinite' }} />
              <div style={{ height: 10, background: T.s3, borderRadius: 4, width: '75%', animation: 'pulseA 1.5s infinite 0.2s' }} />
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      {/* Quick action chips */}
      <div style={{ padding: '0 24px 10px', flexShrink: 0 }}>
        <div className="nscroll" style={{ display: 'flex', gap: 5, overflowX: 'auto', paddingBottom: 2 }}>
          {SUGGESTIONS.map(s => (
            <button
              key={s.text}
              onClick={() => handleQuickAction(s.quickAction)}
              disabled={isGenerating}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 5,
                padding: '5px 11px',
                borderRadius: 20,
                background: T.s3,
                border: `1px solid ${T.border}`,
                color: T.t3,
                cursor: isGenerating ? 'not-allowed' : 'pointer',
                whiteSpace: 'nowrap',
                fontFamily: T.sans,
                fontSize: 11,
                opacity: isGenerating ? 0.5 : 1,
                transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
              }}
            >
              <span style={{ fontSize: 11, display: 'flex', alignItems: 'center', color: T.t3 }}>
                {SUGGESTION_ICONS[s.icon] ?? s.icon}
              </span>
              {s.text}
            </button>
          ))}
        </div>
      </div>

      {/* Input */}
      <div style={{ padding: '0 24px 20px', flexShrink: 0 }}>
        <div
          className="input-focus"
          style={{
            display: 'flex',
            gap: 8,
            alignItems: 'center',
            background: T.s2,
            border: `1px solid ${T.border}`,
            borderRadius: 12,
            padding: '4px 4px 4px 14px',
            transition: 'all 0.2s',
            boxShadow: T.shadow,
          }}
        >
          <input
            className="chat-input"
            value={promptInput}
            onChange={e => setPromptInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !e.nativeEvent.isComposing && handleSend()}
            placeholder="Descreva o que deseja no dispositivo..."
            style={{
              flex: 1,
              background: 'none',
              border: 'none',
              outline: 'none',
              fontFamily: T.sans,
              fontSize: 13,
              color: T.t1,
              padding: '9px 0',
            }}
          />
          <button
            onClick={handleSend}
            disabled={isGenerating || !promptInput.trim()}
            style={{
              width: 36,
              height: 36,
              borderRadius: 9,
              background: promptInput.trim() ? T.violet : T.s4,
              border: `1px solid ${promptInput.trim() ? T.borderV : 'transparent'}`,
              boxShadow: promptInput.trim() ? '0 0 16px rgba(108,71,220,0.3)' : 'none',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              cursor: isGenerating || !promptInput.trim() ? 'not-allowed' : 'pointer',
              flexShrink: 0,
              transition: 'all 0.2s',
            }}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.2" strokeLinecap="round">
              <line x1="5" y1="12" x2="19" y2="12" />
              <polyline points="12 5 19 12 12 19" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  )
}
