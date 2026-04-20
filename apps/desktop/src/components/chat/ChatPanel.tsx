import { Fragment } from 'react'
import type { RefObject } from 'react'
import ReactMarkdown from 'react-markdown'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import type { ChatMessage, PendingWidget, QuickAction, WidgetData } from '../../types/desktop'
import { SUGGESTIONS } from '../../types/desktop'

type ChatPanelProps = {
  connected: boolean
  chatHistory: ChatMessage[]
  isGenerating: boolean
  promptInput: string
  setPromptInput: (value: string) => void
  handleSend: () => Promise<void>
  handleStop: () => void
  clearChatHistory: () => void
  chatEndRef: RefObject<HTMLDivElement | null>
  handleQuickAction: (qa: QuickAction) => Promise<void>
  pendingActions: PendingWidget[]
  approveAction: (id: string, approved: boolean) => Promise<void>
  deviceWidgets: WidgetData[]
  thinkingStep: string | null
  streamingContent: string | null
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

// Namespaces que são singleton — se já existe no layout, esconde a sugestão
const SUGGESTION_NAMESPACE: Record<string, string> = {
  'Controle de Mídia': 'media',
  'Monitor de CPU': 'system_stats',
}

export function ChatPanel({
  connected,
  chatHistory,
  isGenerating,
  promptInput,
  setPromptInput,
  handleSend,
  handleStop,
  clearChatHistory,
  chatEndRef,
  handleQuickAction,
  pendingActions,
  approveAction,
  deviceWidgets,
  thinkingStep,
  streamingContent,
}: ChatPanelProps) {
  const { T } = useTheme()

  const activeNamespaces = new Set(deviceWidgets.map(w => w._source_plugin ?? w.type))

  const visibleSuggestions = SUGGESTIONS.filter(s => {
    const ns = SUGGESTION_NAMESPACE[s.text]
    return !ns || !activeNamespaces.has(ns)
  })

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

        {chatHistory.map((m, i) => (
          <Fragment key={i}>
            {m.sessionBoundary && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, margin: '4px 0' }}>
                <div style={{ flex: 1, height: 1, background: `linear-gradient(90deg, transparent, ${T.border})` }} />
                <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4, letterSpacing: '0.14em', whiteSpace: 'nowrap' }}>
                  SESSÃO ANTERIOR
                </span>
                <div style={{ flex: 1, height: 1, background: `linear-gradient(90deg, ${T.border}, transparent)` }} />
              </div>
            )}
          <div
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
                <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t1, lineHeight: 1.6 }}>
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
                  // Auto-approved (no pendingId)
                  <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t2, lineHeight: 1.6 }}>
                    {m.content}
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

            ) : m.variant ? (
              // Variant messages: success, error, info, muted — compact single-line status
              <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}>
                {m.variant === 'success' && (
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.green} strokeOpacity="0.8" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                    <path d="M20 6L9 17l-5-5" strokeDasharray="20" strokeDashoffset="20" style={{ animation: 'drawStroke 0.35s ease forwards' }} />
                  </svg>
                )}
                {m.variant === 'error' && (
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.amber} strokeOpacity="0.7" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                    <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
                    <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
                  </svg>
                )}
                {m.variant === 'info' && (
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.t4} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                    <circle cx="12" cy="12" r="10" /><line x1="12" y1="16" x2="12" y2="12" /><line x1="12" y1="8" x2="12.01" y2="8" />
                  </svg>
                )}
                <span style={{
                  fontFamily: T.sans, fontSize: 13, lineHeight: 1.5,
                  color: m.variant === 'success' ? T.t3 : m.variant === 'error' ? T.amber : m.variant === 'muted' ? T.t4 : T.t4,
                }}>
                  {m.content}
                </span>
              </span>
            ) : (
              // Standard AI text response — render with Markdown
              <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t2, lineHeight: 1.6 }}>
                <ReactMarkdown
                  components={{
                    p: ({ children }) => <p style={{ margin: '0 0 5px' }}>{children}</p>,
                    strong: ({ children }) => <strong style={{ color: T.t1, fontWeight: 600 }}>{children}</strong>,
                    em: ({ children }) => <em style={{ color: T.t2, fontStyle: 'italic' }}>{children}</em>,
                    ul: ({ children }) => <ul style={{ margin: '3px 0', paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 2 }}>{children}</ul>,
                    ol: ({ children }) => <ol style={{ margin: '3px 0', paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 2 }}>{children}</ol>,
                    li: ({ children }) => <li style={{ color: T.t2, lineHeight: 1.5 }}>{children}</li>,
                    code: ({ children }) => <code style={{ fontFamily: T.mono, fontSize: 11, color: T.cyan, background: `${T.cyan}14`, borderRadius: 4, padding: '1px 5px' }}>{children}</code>,
                    pre: ({ children }) => <pre style={{ fontFamily: T.mono, fontSize: 11, background: T.s2, borderRadius: 6, padding: '8px 10px', overflowX: 'auto', margin: '4px 0' }}>{children}</pre>,
                    h1: ({ children }) => <p style={{ fontWeight: 700, fontSize: 14, color: T.t1, margin: '4px 0 2px' }}>{children}</p>,
                    h2: ({ children }) => <p style={{ fontWeight: 600, fontSize: 13, color: T.t1, margin: '4px 0 2px' }}>{children}</p>,
                    h3: ({ children }) => <p style={{ fontWeight: 600, fontSize: 12, color: T.t2, margin: '4px 0 2px' }}>{children}</p>,
                  }}
                >
                  {m.content}
                </ReactMarkdown>
              </div>
            )}
          </div>
          </Fragment>
        ))}

        {/* Texto sendo gerado em streaming */}
        {streamingContent && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, alignSelf: 'flex-start', maxWidth: '82%', animation: 'msgIn 0.3s cubic-bezier(0.16,1,0.3,1) both' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 2, marginBottom: 2 }}>
              <NexusLogo size={12} color={T.violet2} thinking />
              <span style={{ fontFamily: T.mono, fontSize: 10, color: T.t3, letterSpacing: '0.14em' }}>NEXUS CORE</span>
            </div>
            <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t2, lineHeight: 1.6 }}>
              <ReactMarkdown
                components={{
                  p: ({ children }) => <p style={{ margin: '0 0 5px' }}>{children}</p>,
                  strong: ({ children }) => <strong style={{ color: T.t1, fontWeight: 600 }}>{children}</strong>,
                  ul: ({ children }) => <ul style={{ margin: '3px 0', paddingLeft: 18 }}>{children}</ul>,
                  li: ({ children }) => <li style={{ color: T.t2, lineHeight: 1.5 }}>{children}</li>,
                  code: ({ children }) => <code style={{ fontFamily: T.mono, fontSize: 11, color: T.cyan, background: `${T.cyan}14`, borderRadius: 4, padding: '1px 5px' }}>{children}</code>,
                }}
              >
                {streamingContent}
              </ReactMarkdown>
              <span style={{
                display: 'inline-block', width: 2, height: 13,
                background: T.violet2, marginLeft: 2, verticalAlign: 'middle',
                animation: 'pulseA 0.9s ease-in-out infinite',
              }} />
            </div>
          </div>
        )}

        {/* Loading state — só aparece quando não há texto em streaming */}
        {isGenerating && !streamingContent && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 2, alignSelf: 'flex-start', animation: 'msgIn 0.3s ease both' }}>
            <NexusLogo size={12} color={T.violet2} thinking />
            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <span style={{ fontFamily: T.mono, fontSize: 10, color: T.violet2, letterSpacing: '0.14em', animation: 'thinkingLabel 1.4s ease-in-out infinite' }}>
                PROCESSANDO
              </span>
              {thinkingStep && (
                <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4, letterSpacing: '0.1em' }}>
                  {thinkingStep}
                </span>
              )}
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      {/* Quick action chips */}
      <div style={{ padding: '0 24px 10px', flexShrink: 0 }}>
        <div className="nscroll" style={{ display: 'flex', gap: 5, overflowX: 'auto', paddingBottom: 2 }}>
          {visibleSuggestions.map(s => (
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
            disabled={!connected || isGenerating}
            placeholder={connected ? 'Descreva o que deseja no dispositivo...' : 'Sem conexão com o servidor...'}
            style={{
              flex: 1,
              background: 'none',
              border: 'none',
              outline: 'none',
              fontFamily: T.sans,
              fontSize: 13,
              color: connected ? T.t1 : T.t4,
              padding: '9px 0',
              cursor: connected ? 'text' : 'not-allowed',
            }}
          />
          {isGenerating ? (
            <button
              onClick={handleStop}
              title="Cancelar geração"
              style={{
                width: 36,
                height: 36,
                borderRadius: 9,
                background: T.rose + '22',
                border: `1px solid ${T.rose}55`,
                boxShadow: `0 0 12px ${T.rose}33`,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: 'pointer',
                flexShrink: 0,
                transition: 'all 0.2s',
                animation: 'stopPulse 1.4s ease-in-out infinite',
              }}
            >
              <svg width="11" height="11" viewBox="0 0 11 11" fill={T.rose}>
                <rect x="0" y="0" width="11" height="11" rx="2.5" />
              </svg>
            </button>
          ) : (
            <button
              onClick={handleSend}
              disabled={!connected || !promptInput.trim()}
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
                cursor: !promptInput.trim() ? 'not-allowed' : 'pointer',
                flexShrink: 0,
                transition: 'all 0.2s',
              }}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.2" strokeLinecap="round">
                <line x1="5" y1="12" x2="19" y2="12" />
                <polyline points="12 5 19 12 12 19" />
              </svg>
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
