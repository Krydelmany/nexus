import React, { Fragment, Suspense, lazy, useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import type { WidgetSize } from 'shared-types'
import { NEXUS_POLAR_DEEP } from 'shared-types'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import type { ChatMessage, PendingWidget, QuickAction, QuickActionResult, WidgetData, UserProfile } from '../../types/desktop'
import { SUGGESTIONS } from '../../types/desktop'
import { GridPreviewVisual } from './GridPreviewVisual'
import { EmptyStateGreeting } from './EmptyStateGreeting'
import { ChatModelPicker } from './ChatModelPicker'
import { buildDisplayMessages, messageIdentity, selectEnteringMessageIdentities } from '../../utils/chatMessageFlow'
import { formatChatMessageTime } from '../../utils/chatSession'
import { getLatestNexusLogoMessageIndex } from './nexusLogoVisibility'
import { scheduleClearChatConfirmationExpiry } from './clearChatConfirmation'
import { closeMenuOnFocusLeave } from './focusBoundary'
import { canSendChatPrompt, sendChatPrompt } from './sendChatPrompt'
import { quickActionsAvailable, triggerQuickActionIfAvailable } from './quickActionAvailability'

type ChatPanelProps = {
  connected: boolean
  chatHistory: ChatMessage[]
  isGenerating: boolean
  promptInput: string
  setPromptInput: (value: string) => void
  handleSend: (textOverride?: string) => Promise<void>
  handleStop: () => void
  clearChatHistory: () => void
  chatEndRef: RefObject<HTMLDivElement | null>
  handleQuickAction: (qa: QuickAction, label?: string, size?: WidgetSize, feedback?: 'status' | 'assistant') => Promise<QuickActionResult>
  pendingActions: PendingWidget[]
  approveAction: (id: string, approved: boolean) => Promise<boolean>
  deviceWidgets: WidgetData[]
  thinkingStep: string | null
  streamingContent: string | null
  streamingMessageId: string | null
  activeProfile?: UserProfile | null
}

// Ícones das sugestões — chaves semânticas (ver SUGGESTIONS em types/desktop.ts)
const suggestionIcon = (paths: React.ReactNode) => (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    {paths}
  </svg>
)

const SUGGESTION_ICONS: Record<string, React.ReactNode> = {
  media: suggestionIcon(<>
    <path d="M9 18V5l12-2v13" />
    <circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
  </>),
  timer: suggestionIcon(<>
    <circle cx="12" cy="12" r="10" />
    <polyline points="12 6 12 12 16 14" />
  </>),
  cpu: suggestionIcon(<>
    <rect x="4" y="4" width="16" height="16" rx="2" />
    <rect x="9" y="9" width="6" height="6" />
    <path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 15h3M1 9h3M1 15h3" />
  </>),
  bitcoin: suggestionIcon(
    <path d="M12 2v20M8 6h6a3 3 0 010 6H8v-6zM8 12h7a3 3 0 010 6H8v-6z" />
  ),
  weather: suggestionIcon(<>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
  </>),
  dollar: suggestionIcon(<>
    <line x1="12" y1="1" x2="12" y2="23" />
    <path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />
  </>),
  pomodoro: suggestionIcon(<>
    <circle cx="12" cy="13" r="8" />
    <path d="M12 9v4l2.5 2.5" />
    <path d="M9 2h6" />
  </>),
  reminder: suggestionIcon(<>
    <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
    <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
  </>),
  deck: suggestionIcon(<>
    <rect x="3" y="3" width="7" height="7" rx="1.5" />
    <rect x="14" y="3" width="7" height="7" rx="1.5" />
    <rect x="3" y="14" width="7" height="7" rx="1.5" />
    <rect x="14" y="14" width="7" height="7" rx="1.5" />
  </>),
}

// Namespaces que são singleton — se já existe no layout, esconde a sugestão
const SUGGESTION_NAMESPACE: Record<string, string> = {
  'Controle de Mídia': 'media',
  'Monitor de CPU': 'system_stats',
  'Pomodoro completo': 'pomodoro',
}

const MarkdownMessage = lazy(() => import('./MarkdownMessage'))

function DeferredMarkdownMessage({
  content,
  animateText = false,
}: {
  content: string
  animateText?: boolean
}) {
  return (
    <Suspense
      fallback={(
        <span data-markdown-loading="true" style={{ whiteSpace: 'pre-wrap' }}>
          {content}
        </span>
      )}
    >
      <MarkdownMessage content={content} animateText={animateText} />
    </Suspense>
  )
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
  streamingMessageId,
  activeProfile,
}: ChatPanelProps) {
  const { T, themeKey } = useTheme()
  const inputRef = useRef<HTMLInputElement>(null)
  const clearChatConfirmTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [showScrollDown, setShowScrollDown] = useState(false)
  const [clearChatConfirm, setClearChatConfirm] = useState(false)
  const [widgetMenuOpen, setWidgetMenuOpen] = useState(false)
  const activeNamespaces = new Set(deviceWidgets.map(widget => widget._source_plugin ?? widget.type))
  const displayMessages = buildDisplayMessages(chatHistory, streamingContent, streamingMessageId)
  const latestNexusLogoMessageIndex = getLatestNexusLogoMessageIndex(displayMessages)
  // Entrada animada só para mensagens inéditas: o histórico restaurado e um remount
  // (troca de tela/tema) aparecem em repouso. hasEnteredOnce nasce true para que a
  // primeira mensagem nova depois do mount ainda anime. Padrão de estado derivado do
  // React: setState guardado durante o render evita replay sem cancelar a animação.
  const messageIdentities = displayMessages.map(messageIdentity)
  const [entryAnimation, setEntryAnimation] = useState(() => ({
    seen: new Set(messageIdentities),
    entering: new Set<string>(),
    hasEnteredOnce: true,
  }))
  if (messageIdentities.some(identity => !entryAnimation.seen.has(identity))) {
    const next = selectEnteringMessageIdentities(messageIdentities, entryAnimation.seen, entryAnimation.hasEnteredOnce)
    setEntryAnimation({
      seen: next.seen,
      // Acumula: uma mensagem que já começou a animar não pode ter o estilo removido
      // enquanto a animação corre (a chegada do streaming não deve cortar a do usuário).
      entering: new Set([...entryAnimation.entering, ...next.entering]),
      hasEnteredOnce: true,
    })
  }
  const enteringMessages = entryAnimation.entering
  // Ao terminar, o estilo da animação é removido: `display:none` (troca de tela)
  // reinicia animações CSS ao reexibir, e sem o inline não existe replay.
  const handleMessageAnimationEnd = (identity: string) => (event: React.AnimationEvent<HTMLDivElement>) => {
    if (event.target !== event.currentTarget || event.animationName !== 'msgInSpring') return
    setEntryAnimation(previous => {
      if (!previous.entering.has(identity)) return previous
      const entering = new Set(previous.entering)
      entering.delete(identity)
      return { ...previous, entering }
    })
  }
  const chatAvailability = {
    connected,
    isGenerating,
    hasPendingAction: pendingActions.length > 0,
  }
  const quickActionAvailability = { connected, isGenerating }
  const quickActionsEnabled = quickActionsAvailable(quickActionAvailability)
  const canSend = canSendChatPrompt(promptInput, chatAvailability)
  const [previousQuickActionsEnabled, setPreviousQuickActionsEnabled] = useState(quickActionsEnabled)
  if (previousQuickActionsEnabled !== quickActionsEnabled) {
    setPreviousQuickActionsEnabled(quickActionsEnabled)
    if (!quickActionsEnabled && widgetMenuOpen) setWidgetMenuOpen(false)
  }

  const visibleSuggestions = SUGGESTIONS.filter(suggestion => {
    const namespace = SUGGESTION_NAMESPACE[suggestion.text]
    return !namespace || !activeNamespaces.has(namespace)
  })

  useEffect(() => () => {
    if (clearChatConfirmTimerRef.current !== null) {
      clearTimeout(clearChatConfirmTimerRef.current)
    }
  }, [])

  const handleScroll = (e: React.UIEvent<HTMLDivElement>) => {
    const { scrollTop, scrollHeight, clientHeight } = e.currentTarget
    setShowScrollDown(scrollHeight - scrollTop - clientHeight > 100)
  }

  return (
    <div className="nscroll" onScroll={handleScroll} style={{
      flex: 1,
      minWidth: 0,
      display: 'flex',
      flexDirection: 'column',
      overflowY: 'auto',
      overflowX: 'hidden',
      borderRight: `1px solid ${T.border}`,
      position: 'relative',
    }}>
      {/* Floating Actions */}
      {chatHistory.length > 0 && (
        <div style={{ position: 'sticky', top: 0, zIndex: 15, pointerEvents: 'none', height: 0 }}>
          <div style={{ 
            position: 'absolute', 
            top: 0, left: 0, right: 0, 
            height: 60, 
            background: themeKey.startsWith('dark') ? 'linear-gradient(to top, rgba(0,0,0,0) 0%, rgba(0,0,0,0.4) 50%, rgba(0,0,0,0.9) 100%)' : 'linear-gradient(to top, rgba(255,255,255,0) 0%, rgba(255,255,255,0.5) 50%, rgba(255,255,255,0.95) 100%)',
          }} />
          <div style={{ position: 'absolute', top: 16, right: 24, display: 'flex' }}>
            <button
              className="tactile-btn"
              onClick={() => {
                if (clearChatConfirm) {
                  clearChatHistory()
                  if (clearChatConfirmTimerRef.current !== null) {
                    clearTimeout(clearChatConfirmTimerRef.current)
                    clearChatConfirmTimerRef.current = null
                  }
                  setClearChatConfirm(false)
                  return
                }
                setClearChatConfirm(true)
                if (clearChatConfirmTimerRef.current !== null) {
                  clearTimeout(clearChatConfirmTimerRef.current)
                }
                clearChatConfirmTimerRef.current = scheduleClearChatConfirmationExpiry(() => {
                  clearChatConfirmTimerRef.current = null
                  setClearChatConfirm(false)
                })
              }}
              title={clearChatConfirm ? 'Clique novamente para apagar a conversa' : 'Limpar conversa'}
              style={{
                pointerEvents: 'auto',
                minHeight: 34,
                padding: '0 11px',
                borderRadius: 8,
                background: clearChatConfirm ? 'rgba(239,68,68,0.14)' : (themeKey.startsWith('dark') ? 'rgba(0,0,0,0.85)' : 'rgba(255,255,255,0.9)'),
                border: `1px solid ${clearChatConfirm ? 'rgba(248,113,113,0.55)' : T.border}`,
                color: clearChatConfirm ? '#fecaca' : T.t2,
                display: 'flex',
                alignItems: 'center',
                gap: 7,
                cursor: 'pointer',
                flexShrink: 0,
                fontFamily: T.sans,
                fontSize: 'calc(12px * var(--ui-scale, 1))',
                fontWeight: 600,
                backdropFilter: 'blur(32px)',
                WebkitBackdropFilter: 'blur(32px)',
                boxShadow: '0 4px 20px rgba(0,0,0,0.26), 0 0 0 1px rgba(255,255,255,0.05)',
                transition: 'all 0.2s',
              }}
            >
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M3 6h18" />
                <path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2" />
              </svg>
              {clearChatConfirm ? 'Confirmar limpeza' : 'Limpar conversa'}
            </button>
          </div>
        </div>
      )}

      {/* Messages — respiro extra no fundo para input flutuante confortável */}
      <div
        style={{
          flex: 1,
          padding: chatHistory.length > 0 ? '76px 24px 32px' : '20px 24px 32px',
          display: 'flex',
          flexDirection: 'column',
          gap: 20,
        }}
      >
        
        {chatHistory.length === 0 && !isGenerating && !streamingContent && (
          <EmptyStateGreeting
            name={activeProfile?.name?.split(' ')[0] || 'Giovani'}
            disabled={!connected}
            onQuickAction={(action, label) => handleQuickAction(action, label, undefined, 'assistant')}
          />
        )}

        {!connected && (
          <div role="status" style={{
            width: '100%', maxWidth: 760, alignSelf: 'center', padding: '10px 12px',
            borderRadius: 12, border: `1px solid ${T.border}`, background: T.s2,
            color: T.t2, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', lineHeight: 1.5,
          }}>
            Nexus Core está offline. Inicie ou verifique o Nexus Core; a conexão será restabelecida automaticamente.
          </div>
        )}

        {displayMessages.map((m, i) => {
          const pendingAction = m.pendingId ? pendingActions.find(action => action.id === m.pendingId) : undefined
          const canApplyDynamicAction = Boolean(
            pendingAction?.dynamicHtml
            || (pendingAction?.astAnalysis?.ast_precheck && pendingAction.astAnalysis.restricted_python),
          )
          const shouldAnimateEntry = enteringMessages.has(messageIdentity(m))
          const messageEntryIdentity = messageIdentity(m)

          return (
          <Fragment key={m.id ?? `history-${i}`}>
            {m.sessionBoundary && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, margin: '4px 0' }}>
                <div style={{ flex: 1, height: 1, background: `linear-gradient(90deg, transparent, ${T.border})` }} />
                <span style={{ fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t3, letterSpacing: '0.08em', whiteSpace: 'nowrap' }}>
                  SESSÃO ANTERIOR
                </span>
                <div style={{ flex: 1, height: 1, background: `linear-gradient(90deg, ${T.border}, transparent)` }} />
              </div>
            )}
          <div
            onAnimationEnd={handleMessageAnimationEnd(messageEntryIdentity)}
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: 6,
              alignItems: m.role === 'user' ? 'flex-end' : 'flex-start',
              width: '100%',
              maxWidth: 760,
              alignSelf: 'center',
              animation: shouldAnimateEntry ? 'msgInSpring 0.5s cubic-bezier(0.16,1,0.3,1) both' : undefined,
            }}
          >
            {/* Sender label */}
            {i === latestNexusLogoMessageIndex && m.role === 'model' && (
              <div
                title="Nexus"
                aria-label="Resposta do Nexus"
                style={{
                  width: 32, height: 32, marginLeft: 1, marginBottom: 2,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  borderRadius: '50%', background: T.s2, border: `1px solid ${T.border}`,
                }}
              >
                <NexusLogo size={28} thinking={m.isStreaming} />
              </div>
            )}
            {m.role === 'user' && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginRight: 2, marginBottom: 2 }}>
                <span style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2, letterSpacing: '0.04em', fontWeight: 600 }}>{activeProfile ? activeProfile.name : 'Você'}</span>
                {formatChatMessageTime(m.timestamp) && (
                  <span style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3 }}>
                    {formatChatMessageTime(m.timestamp)}
                  </span>
                )}
              </div>
            )}

            {/* Message body */}
            {m.role === 'user' ? (
              <div style={{
                padding: '11px 15px',
                borderRadius: '18px 4px 18px 18px',
                background: themeKey.endsWith('-mono') ? T.violet : NEXUS_POLAR_DEEP,
                border: 'none',
                fontFamily: T.sans,
                fontSize: 'calc(13px * var(--ui-scale, 1))',
                color: T.violetT,
                lineHeight: 1.6,
                boxShadow: '0 1px 3px rgba(0,0,0,0.2)',
              }}>
                {m.content}
              </div>

            ) : m.isStreaming ? (
              <div className="streaming-content" style={{ fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', color: T.t1, lineHeight: 1.65 }}>
                <DeferredMarkdownMessage content={m.content} animateText />
              </div>

            ) : m.isError ? (
              <div style={{ fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', color: T.rose, lineHeight: 1.65 }}>
                {m.content}
                {m.gridPreview && <div style={{ marginTop: 8 }}><GridPreviewVisual gridPreview={m.gridPreview} T={T} /></div>}
              </div>

                ) : m.type === 'widget' ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {m.content && m.content.trim() !== m.widgetName?.trim() && (
                  <div style={{ fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', color: T.t1, lineHeight: 1.65 }}>
                    {m.content}
                  </div>
                )}
                {pendingAction ? (
                  <div style={{
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 9,
                    background: T.s2,
                    border: `1px solid ${T.border}`,
                    borderRadius: 10,
                    padding: '12px 14px',
                  }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div style={{
                        width: 28, height: 28, borderRadius: 8,
                        background: T.s3, border: `1px solid ${T.border}`,
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        color: T.t2, flexShrink: 0,
                      }}>
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                          <path d="M20 6 9 17l-5-5" />
                        </svg>
                      </div>
                      <div style={{ flex: 1 }}>
                        <div style={{ fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t2, fontWeight: 600, marginBottom: 2 }}>
                          {pendingAction.isDynamic ? 'Widget pronto para aplicar' : 'Posso aplicar esta alteração?'}
                        </div>
                        <div style={{ fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t3 }}>
                          {m.widgetName || m.content}
                        </div>
                      </div>
                    </div>
                    {pendingAction.isDynamic ? (
                      <>
                        <div style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, lineHeight: 1.5 }}>
                          A análise automática foi concluída. Se quiser, você pode revisar o código no painel lateral.
                        </div>
                        <button
                          onClick={() => approveAction(m.pendingId!, true)}
                          disabled={!canApplyDynamicAction}
                          style={{
                            width: '100%', padding: '8px 10px', borderRadius: 7,
                            background: T.s3, border: `1px solid ${T.border}`,
                            color: T.t1, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600,
                            cursor: canApplyDynamicAction ? 'pointer' : 'not-allowed',
                            opacity: canApplyDynamicAction ? 1 : 0.45,
                          }}
                        >
                          Aplicar widget
                        </button>
                      </>
                    ) : (
                      <div style={{ display: 'flex', gap: 7 }}>
                        <button
                          onClick={() => approveAction(m.pendingId!, true)}
                          style={{
                            flex: 1, padding: '8px 10px', borderRadius: 7,
                            background: T.s3, border: `1px solid ${T.border}`,
                            color: T.t1, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600,
                            cursor: 'pointer',
                          }}
                        >
                          Aplicar alteração
                        </button>
                        <button
                          onClick={() => approveAction(m.pendingId!, false)}
                          style={{
                            padding: '8px 10px', borderRadius: 7,
                            background: 'transparent', border: `1px solid transparent`,
                            color: T.t3, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))',
                            cursor: 'pointer',
                          }}
                        >
                          Agora não
                        </button>
                      </div>
                    )}
                  </div>
                ) : (
                  // Resolvido ou auto-aprovado (sem pendingId) — mesmo estado visual
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, opacity: 0.6 }}>
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.green} strokeOpacity="0.8" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
                        <path d="M20 6L9 17l-5-5" strokeDasharray="20" strokeDashoffset="20" style={{ animation: 'drawStroke 0.35s ease forwards' }} />
                      </svg>
                      <div style={{ fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', color: T.t2 }}>{m.widgetName}</div>
                    </div>
                    {m.gridPreview && <GridPreviewVisual gridPreview={m.gridPreview} T={T} />}
                  </div>
                )}
              </div>

            ) : m.type === 'system' ? (
              <div style={{
                padding: '4px 12px',
                borderLeft: `2px solid ${T.border}`,
                fontFamily: T.sans,
                fontSize: 'calc(12px * var(--ui-scale, 1))',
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
                {m.variant === 'warning' && (
                  // Aviso de sistema: voz separada do assistente — nota discreta, não erro
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke={T.amber} strokeOpacity="0.45" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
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
                  fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', lineHeight: 1.5,
                  color: m.variant === 'success' ? T.t3 : m.variant === 'error' ? T.amber : m.variant === 'warning' ? T.t3 : m.variant === 'muted' ? T.t4 : T.t4,
                }}>
                  {m.content}
                </span>
              </span>
            ) : (
              // Standard AI text response — render with Markdown
              <div style={{ fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', color: T.t1, lineHeight: 1.65 }}>
                <DeferredMarkdownMessage content={m.content} />
              </div>
            )}
          </div>
          </Fragment>
        )})}

        {/* Loading state — só aparece quando não há texto em streaming */}
        {isGenerating && !streamingContent && (
          <div style={{ display: 'flex', width: '100%', maxWidth: 760, alignItems: 'center', gap: 6, marginLeft: 2, alignSelf: 'center', animation: 'msgInSpring 0.4s ease both' }}>
            <NexusLogo size={28} thinking />
            <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
              <span style={{ fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t2, letterSpacing: '0.1em' }}>
                PROCESSANDO
              </span>
              {thinkingStep && (
                <span style={{ fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t3 }}>
                  {thinkingStep}
                </span>
              )}
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      {/* Sticky Input Area — levemente elevada, como IAs modernas (conforto) */}
      <div style={{
        position: 'sticky',
        bottom: 0,
        zIndex: 20,
        padding: '16px 24px 28px',
        background: themeKey.startsWith('dark') ? 'linear-gradient(to bottom, rgba(0,0,0,0) 0%, rgba(0,0,0,0.65) 30%, rgba(0,0,0,0.96) 100%)' : 'linear-gradient(to bottom, rgba(255,255,255,0) 0%, rgba(255,255,255,0.75) 30%, rgba(255,255,255,1) 100%)',
        display: 'flex',
        justifyContent: 'center',
      }}>
        <div style={{ width: '100%', maxWidth: 760, position: 'relative', display: 'flex', flexDirection: 'column' }}>
          {showScrollDown && (
            <button
              onClick={() => chatEndRef.current?.closest('.nscroll')?.scrollTo({ top: 999999, behavior: 'smooth' })}
              title="Descer para o final"
              style={{
                position: 'absolute',
                bottom: '100%',
                right: 0,
                marginBottom: 16,
                width: 38,
                height: 38,
                borderRadius: '50%',
                background: themeKey.startsWith('dark') ? 'rgba(25, 25, 28, 0.95)' : 'rgba(255, 255, 255, 0.95)',
                backdropFilter: 'blur(24px)',
                WebkitBackdropFilter: 'blur(24px)',
                border: `1px solid ${T.border}`,
                boxShadow: '0 4px 16px rgba(0,0,0,0.3), inset 0 1px 0 rgba(255,255,255,0.1)',
                color: T.t1,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: 'pointer',
                zIndex: 100,
                transition: 'all 0.2s',
              }}
              onMouseEnter={e => { e.currentTarget.style.color = T.violet; e.currentTarget.style.transform = 'scale(1.05)' }}
              onMouseLeave={e => { e.currentTarget.style.color = T.t1; e.currentTarget.style.transform = 'none' }}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <path d="M6 9l6 6 6-6"/>
              </svg>
            </button>
          )}
          {/* Input — centrado, mais arredondado e elevado */}
          <div style={{ flexShrink: 0 }}>
            <div
              className={`input-focus${isGenerating ? ' input-focus--processing' : ''}`}
              style={{
                display: 'flex',
                gap: 8,
                overflow: 'visible',
                ['--nexus-input-accent' as string]: themeKey.endsWith('-mono') ? T.violet : NEXUS_POLAR_DEEP,
                alignItems: 'center',
                background: themeKey.startsWith('dark') ? '#1C1C1E' : '#FFFFFF',
                border: `1px solid ${T.border}`,
                borderRadius: 12,
                padding: '7px 10px 7px 8px',
                transition: 'border-color 0.2s, background 0.2s',
                boxShadow: '0 4px 16px rgba(0,0,0,0.18)',
              }}
            >
          <div
            onBlur={event =>
              closeMenuOnFocusLeave(event.currentTarget, event.relatedTarget, () =>
                setWidgetMenuOpen(false),
              )
            }
            style={{ position: 'relative', flexShrink: 0 }}
          >
            <button
              className="tactile-btn"
              onClick={() => {
                if (!quickActionsEnabled) {
                  setWidgetMenuOpen(false)
                  return
                }
                setWidgetMenuOpen(open => !open)
              }}
              disabled={isGenerating || !connected}
              aria-label="Adicionar widget"
              aria-expanded={widgetMenuOpen && quickActionsEnabled}
              title="Adicionar widget"
              style={{
                width: 36, height: 36, borderRadius: 9,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: widgetMenuOpen && quickActionsEnabled ? T.s3 : 'transparent', border: `1px solid ${widgetMenuOpen && quickActionsEnabled ? T.border : 'transparent'}`,
                color: T.t2, cursor: isGenerating || !connected ? 'not-allowed' : 'pointer',
                opacity: isGenerating || !connected ? 0.5 : 1,
                transition: 'all 0.2s',
              }}
              onMouseEnter={event => { if (!widgetMenuOpen && quickActionsEnabled) event.currentTarget.style.background = T.s3 }}
              onMouseLeave={event => { if (!widgetMenuOpen || !quickActionsEnabled) event.currentTarget.style.background = 'transparent' }}
            >
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </button>
            {widgetMenuOpen && quickActionsEnabled && (
              <div className="nscroll" role="menu" style={{
                position: 'absolute', left: 0, bottom: 'calc(100% + 10px)', zIndex: 30,
                width: 228, maxHeight: 280, overflowY: 'auto', padding: 6,
                background: themeKey.startsWith('dark') ? 'rgba(24,24,28,0.98)' : 'rgba(255,255,255,0.98)',
                border: `1px solid ${T.border}`, borderRadius: 10, boxShadow: T.shadow,
                backdropFilter: 'blur(24px)', WebkitBackdropFilter: 'blur(24px)',
              }}>
                <div style={{ padding: '6px 8px 7px', fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t3, letterSpacing: '0.05em' }}>
                  ADICIONAR WIDGET
                </div>
                {visibleSuggestions.map(suggestion => (
                  <button
                    key={suggestion.text}
                    role="menuitem"
                    onClick={() => triggerQuickActionIfAvailable(
                      quickActionAvailability,
                      () => setWidgetMenuOpen(false),
                      () => { void handleQuickAction(suggestion.quickAction, suggestion.text) },
                    )}
                    style={{ width: '100%', padding: '8px', borderRadius: 7, display: 'flex', alignItems: 'center', gap: 8, background: 'transparent', border: 'none', color: T.t2, cursor: 'pointer', fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', textAlign: 'left' }}
                    onMouseEnter={event => { event.currentTarget.style.background = T.s3; event.currentTarget.style.color = T.t1 }}
                    onMouseLeave={event => { event.currentTarget.style.background = 'transparent'; event.currentTarget.style.color = T.t2 }}
                  >
                    <span style={{ display: 'flex', color: T.t3 }}>{SUGGESTION_ICONS[suggestion.icon] ?? suggestion.icon}</span>
                    {suggestion.text}
                  </button>
                ))}
              </div>
            )}
          </div>
          <input
            ref={inputRef}
            className="chat-input"
            name="chat_prompt"
            aria-label="Mensagem para o assistente"
            autoComplete="off"
            value={promptInput}
            onChange={e => setPromptInput(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing && canSend) {
                e.preventDefault()
                sendChatPrompt(promptInput, chatAvailability, handleSend)
                // Focus back on the next tick in case anything steals it
                setTimeout(() => inputRef.current?.focus(), 0)
              }
            }}
            disabled={!connected}
            placeholder={connected ? 'Descreva o que deseja no dispositivo…' : 'Sem conexão com o servidor…'}
            style={{
              flex: 1,
              background: 'none',
              border: 'none',
              outline: 'none',
              fontFamily: T.sans,
              fontSize: 'calc(14px * var(--ui-scale, 1))',
              color: T.t1,
              padding: '9px 0',
              cursor: connected ? (isGenerating ? 'default' : 'text') : 'not-allowed',
              transition: 'color 0.2s',
            }}
          />
          <ChatModelPicker connected={connected} />
          {isGenerating ? (
            <button
              className="tactile-btn"
              onClick={handleStop}
              aria-label="Cancelar geração"
              title="Cancelar geração"
              onMouseEnter={e => { e.currentTarget.style.background = T.s4; e.currentTarget.style.borderColor = T.t3; e.currentTarget.querySelector('rect')!.style.fill = T.t1 }}
              onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.borderColor = T.border; e.currentTarget.querySelector('rect')!.style.fill = T.t3 }}
              style={{
                width: 40,
                height: 40,
                borderRadius: 10,
                background: 'transparent',
                border: `1px solid ${T.border}`,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: 'pointer',
                flexShrink: 0,
                transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
              }}
            >
              <svg width="20" height="20" viewBox="0 0 24 24">
                <rect x="5" y="5" width="14" height="14" rx="2.5" fill={T.t3} style={{ transition: 'fill 0.2s' }} />
              </svg>
            </button>
          ) : (
            <button
              className="tactile-btn"
              onClick={() => sendChatPrompt(promptInput, chatAvailability, handleSend)}
              disabled={!canSend}
              aria-label="Enviar mensagem"
              title="Enviar mensagem"
              style={{
                width: 40,
                height: 40,
                borderRadius: 10,
                background: canSend ? (themeKey.endsWith('-mono') ? T.violet : NEXUS_POLAR_DEEP) : T.s4,
                border: `1px solid ${canSend ? T.borderV : 'transparent'}`,
                boxShadow: canSend ? '0 2px 6px rgba(0,0,0,0.22)' : 'none',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: canSend ? 'pointer' : 'not-allowed',
                flexShrink: 0,
                transition: 'all 0.3s cubic-bezier(0.16, 1, 0.3, 1)',
                transform: canSend ? 'scale(1)' : 'scale(0.95)',
              }}
            >
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke={canSend ? T.violetT : T.t3} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ transition: 'stroke 0.2s' }}>
                {/* Nexus send: paper plane rebalanced to the optical center, with a diamond node beading the fold. */}
                <path d="M21 3.5 14 21l-3.6-8L3 9.7 21 3.5Z" />
                <path d="M21 3.5 10.4 13" />
                <path d="M16.2 6.3l1.5 1.5-1.5 1.5-1.5-1.5Z" fill={canSend ? T.violetT : T.t3} stroke="none" />
              </svg>
            </button>
          )}
          </div>
          <div style={{ textAlign: 'center', marginTop: 8, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t3, letterSpacing: '0.02em' }}>
            Nexus pode cometer erros. Confira respostas importantes.
          </div>
        </div>
      </div>
    </div>
    </div>
  )
}
