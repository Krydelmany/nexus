import React, { Fragment, Suspense, lazy, useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import type { WidgetSize } from 'shared-types'
import { NEXUS_POLAR_DEEP } from 'shared-types'
import { profileFirstName } from '../../utils/profileName'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import { ConfirmButton } from '../shared/ConfirmButton'
import type { ChatMessage, PendingWidget, QuickAction, QuickActionResult, WidgetData, UserProfile } from '../../types/desktop'
import { SUGGESTIONS } from '../../types/desktop'
import { GridPreviewVisual } from './GridPreviewVisual'
import { EmptyStateGreeting } from './EmptyStateGreeting'
import { ChatModelPicker } from './ChatModelPicker'
import { buildDisplayMessages, messageIdentity, selectEnteringMessageIdentities } from '../../utils/chatMessageFlow'
import { formatChatMessageTime, formatSessionAge } from '../../utils/chatSession'
import { getLatestNexusLogoMessageIndex } from './nexusLogoVisibility'
import { scheduleClearChatConfirmationExpiry } from './clearChatConfirmation'
import { closeMenuOnFocusLeave } from './focusBoundary'
import { canSendChatPrompt, sendChatPrompt } from './sendChatPrompt'
import { parseSlashCommand, slashPreview, slashSuggestions, type SlashCommand } from './slashCommands'
import { quickActionsAvailable, triggerQuickActionIfAvailable } from './quickActionAvailability'
import './chat.css'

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
  /** /plugin no chat: leva o pedido para a tela de Plugins, sem passar pela IA do chat. */
  onPluginCommand?: (request: string) => void
  /** /desfazer no chat: volta a última mudança do painel, sem passar pela IA. */
  onUndoLayout?: () => void
}

const SLASH_ICONS: Record<string, React.ReactNode> = {
  '/widget': <><rect x="3" y="3" width="18" height="18" rx="3" /><path d="M12 8v8M8 12h8" /></>,
  '/skin': <><path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.5-.8 1.5-1.6 0-1.3-1-1.6-1-2.6 0-.9.7-1.3 1.6-1.3H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3Z" /><circle cx="7.5" cy="11" r="1" /><circle cx="10" cy="7" r="1" /><circle cx="15" cy="7.5" r="1" /></>,
  '/organizar': <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  '/plugin': <path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3Z" />,
  '/desfazer': <><path d="M9 14 4 9l5-5" /><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11" /></>,
  '/limpar': <><path d="M4 7h16M10 11v6M14 11v6" /><path d="M6 7l1 13h10l1-13M9 7V4h6v3" /></>,
}

function SlashIcon({ command }: { command: SlashCommand }) {
  return (
    <span className="chat-menu__icon" aria-hidden="true">
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
        {SLASH_ICONS[command.name]}
      </svg>
    </span>
  )
}

// Ícones das sugestões — chaves semânticas (ver SUGGESTIONS em types/desktop.ts)
const suggestionIcon = (paths: React.ReactNode) => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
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
  onPluginCommand,
  onUndoLayout,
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
  const chatAccent = themeKey.endsWith('-mono') ? T.violet : NEXUS_POLAR_DEEP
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
    if (event.target !== event.currentTarget || event.animationName !== 'chatMsgIn') return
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
  // Comandos com "/": os locais não esperam a IA; os pedidos seguem as mesmas regras de envio.
  const slash = parseSlashCommand(promptInput)
  const slashHint = slash ? slashPreview(slash) : null
  const slashOptions = slashSuggestions(promptInput)
  const [slashIndex, setSlashIndex] = useState(0)
  const highlighted = slashOptions[Math.min(slashIndex, slashOptions.length - 1)]
  const slashReady = (): boolean => {
    if (!slash || slashHint === null) return false
    const { command, text } = slash
    if (command.kind === 'plugin') return connected && !!onPluginCommand
    if (command.kind === 'prompt') return canSendChatPrompt(command.prompt!(text), chatAvailability)
    if (command.kind === 'undo') return connected && !isGenerating && !!onUndoLayout
    return !isGenerating
  }
  const canSubmit = slash ? slashReady() : canSend
  const submitPrompt = () => {
    if (slash) {
      if (!canSubmit) return
      const { command, text } = slash
      if (command.kind === 'prompt') {
        void handleSend(command.prompt!(text))
        return
      }
      if (command.kind === 'plugin') onPluginCommand?.(text)
      else if (command.kind === 'undo') onUndoLayout?.()
      else clearChatHistory()
      setPromptInput('')
      return
    }
    sendChatPrompt(promptInput, chatAvailability, handleSend)
  }
  const completeCommand = (name: string) => {
    setPromptInput(`${name} `)
    setSlashIndex(0)
    inputRef.current?.focus()
  }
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

  const handleClearChat = () => {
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
  }

  const chatStyle = {
    '--chat-accent': chatAccent,
    '--chat-accent-ink': T.violetT,
    '--chat-composer-bg': themeKey.startsWith('dark') ? '#1C1C1E' : '#FFFFFF',
  } as React.CSSProperties

  return (
    <div className="chat nscroll" onScroll={handleScroll} style={chatStyle}>
      {chatHistory.length > 0 && (
        <div className="chat__top">
          <div className="chat__top-fade" />
          <div className="chat__top-actions">
            <ConfirmButton
              variant="pill"
              armed={clearChatConfirm}
              idleLabel="Limpar conversa"
              armedLabel="Apagar a conversa?"
              onClick={handleClearChat}
              title={clearChatConfirm ? 'Toque de novo para apagar a conversa' : 'Limpar conversa'}
            />
          </div>
        </div>
      )}

      <div className={`chat__thread${chatHistory.length > 0 ? ' chat__thread--history' : ''}`}>
        {chatHistory.length === 0 && !isGenerating && !streamingContent && (
          <EmptyStateGreeting
            name={profileFirstName(activeProfile)}
            disabled={!connected}
            onQuickAction={(action, label) => handleQuickAction(action, label, undefined, 'assistant')}
          />
        )}

        {!connected && (
          <div role="status" className="chat-offline chat__lane">
            <span className="chat-offline__dot" aria-hidden="true" />
            Conectando ao Nexus Core… A conversa volta automaticamente assim que ele responder.
          </div>
        )}

        {displayMessages.map((m, i) => {
          const pendingAction = m.pendingId ? pendingActions.find(action => action.id === m.pendingId) : undefined
          const canApplyDynamicAction = Boolean(
            pendingAction?.dynamicHtml
            || (pendingAction?.astAnalysis?.ast_precheck && pendingAction.astAnalysis.restricted_python),
          )
          const messageEntryIdentity = messageIdentity(m)
          const shouldAnimateEntry = enteringMessages.has(messageEntryIdentity)
          const time = m.role === 'user' ? formatChatMessageTime(m.timestamp) : null

          return (
          <Fragment key={m.id ?? `history-${i}`}>
            {m.sessionBoundary && (
              // Abertura de uma conversa restaurada: legenda + o que mudou, sem linhas.
              <div className="chat-session chat__lane">
                <span className="chat-session__label">
                  Conversa anterior
                  {formatSessionAge(m.timestamp) && <span className="chat-session__age"> · {formatSessionAge(m.timestamp)}</span>}
                </span>
                {m.recap && m.recap.length > 0 && (
                  <ul className="chat-session__recap" aria-label="O que mudou no dispositivo">
                    {m.recap.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}
                  </ul>
                )}
              </div>
            )}
            {!m.recap && (
          <div
            onAnimationEnd={handleMessageAnimationEnd(messageEntryIdentity)}
            className={`chat-msg chat__lane chat-msg--${m.role === 'user' ? 'user' : 'model'}${shouldAnimateEntry ? ' chat-msg--enter' : ''}`}
          >
            {i === latestNexusLogoMessageIndex && m.role === 'model' && (
              <div className="chat-avatar" title="Nexus" aria-label="Resposta do Nexus">
                <NexusLogo size={30} thinking={m.isStreaming} />
              </div>
            )}

            {m.role === 'user' ? (
              <>
                <div className="chat-bubble">{m.content}</div>
                {time && <span className="chat-msg__time">{time}</span>}
              </>

            ) : m.isStreaming ? (
              <div className="chat-text streaming-content">
                <DeferredMarkdownMessage content={m.content} animateText />
              </div>

            ) : m.isError ? (
              <div className="chat-text chat-text--error">
                {m.content}
                {m.gridPreview && <div style={{ marginTop: 8 }}><GridPreviewVisual gridPreview={m.gridPreview} T={T} /></div>}
              </div>

            ) : m.type === 'widget' ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {m.content && m.content.trim() !== m.widgetName?.trim() && (
                  <div className="chat-text">{m.content}</div>
                )}
                {pendingAction ? (
                  <div className="chat-approval">
                    <div className="chat-approval__head">
                      <span className="chat-approval__icon" aria-hidden="true">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                          <rect x="3" y="3" width="7" height="7" rx="1.5" />
                          <rect x="14" y="3" width="7" height="7" rx="1.5" />
                          <rect x="3" y="14" width="7" height="7" rx="1.5" />
                          <path d="M17.5 14v7M14 17.5h7" />
                        </svg>
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <div className="chat-approval__title">
                          {pendingAction.isDynamic ? 'Widget pronto para aplicar' : 'Posso aplicar esta alteração?'}
                        </div>
                        <div className="chat-approval__name">{m.widgetName || m.content}</div>
                      </div>
                    </div>
                    {pendingAction.isDynamic && (
                      <p className="chat-approval__note">
                        A análise automática foi concluída. Se quiser, você pode revisar o código no painel lateral.
                      </p>
                    )}
                    <div className="chat-approval__actions">
                      <button
                        type="button"
                        className="nx-btn nx-btn--primary"
                        onClick={() => approveAction(m.pendingId!, true)}
                        disabled={pendingAction.isDynamic && !canApplyDynamicAction}
                      >
                        {pendingAction.isDynamic ? 'Aplicar widget' : 'Aplicar alteração'}
                      </button>
                      {!pendingAction.isDynamic && (
                        <button type="button" className="nx-btn chat-approval__dismiss" onClick={() => approveAction(m.pendingId!, false)}>
                          Agora não
                        </button>
                      )}
                    </div>
                  </div>
                ) : (
                  // Resolvido ou auto-aprovado (sem pendingId) — mesmo estado visual
                  <div className="chat-done">
                    <span className="chat-done__chip">
                      <span className="chat-done__check" aria-hidden="true">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                          <path d="M20 6L9 17l-5-5" />
                        </svg>
                      </span>
                      <span>{m.widgetName}</span>
                    </span>
                    {m.gridPreview && <GridPreviewVisual gridPreview={m.gridPreview} T={T} />}
                  </div>
                )}
              </div>

            ) : m.type === 'system' ? (
              <div className="chat-system">{m.content}</div>

            ) : m.variant ? (
              // Variant messages: success, error, info, muted — compact single-line status
              <span className={`chat-status chat-status--${m.variant}`}>
                {m.variant === 'success' && (
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M20 6L9 17l-5-5" />
                  </svg>
                )}
                {(m.variant === 'error' || m.variant === 'warning') && (
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
                    <line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" />
                  </svg>
                )}
                {m.variant === 'info' && (
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <circle cx="12" cy="12" r="10" /><line x1="12" y1="16" x2="12" y2="12" /><line x1="12" y1="8" x2="12.01" y2="8" />
                  </svg>
                )}
                <span>{m.content}</span>
              </span>
            ) : (
              // Standard AI text response — render with Markdown
              <div className="chat-text">
                <DeferredMarkdownMessage content={m.content} />
              </div>
            )}
          </div>
            )}
          </Fragment>
        )})}

        {/* Pensando — só aparece enquanto não há texto em streaming */}
        {isGenerating && !streamingContent && (
          <div className="chat-thinking chat__lane" role="status">
            <NexusLogo size={30} thinking />
            <div className="chat-thinking__text">
              <span className="chat-thinking__label">Pensando</span>
              {thinkingStep && <span key={thinkingStep} className="chat-thinking__step">{thinkingStep}</span>}
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      <div className="chat__dock">
        <div className="chat__dock-inner">
          {showScrollDown && (
            <button
              type="button"
              className="chat-scroll-down"
              onClick={() => chatEndRef.current?.closest('.nscroll')?.scrollTo({ top: 999999, behavior: 'smooth' })}
              aria-label="Descer para o final"
              title="Descer para o final"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 5v14M6 13l6 6 6-6" />
              </svg>
            </button>
          )}
          <div
            className={`chat-composer input-focus${isGenerating ? ' input-focus--processing' : ''}`}
            style={{ ['--nexus-input-accent' as string]: chatAccent }}
          >
            <span className="chat-composer__aura" aria-hidden="true" />
            <div
              onBlur={event =>
                closeMenuOnFocusLeave(event.currentTarget, event.relatedTarget, () =>
                  setWidgetMenuOpen(false),
                )
              }
              style={{ position: 'relative', flexShrink: 0 }}
            >
              <button
                type="button"
                className="chat-icon-btn"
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
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M12 5v14M5 12h14" />
                </svg>
              </button>
              {widgetMenuOpen && quickActionsEnabled && (
                <div className="chat-menu chat-menu--widgets nscroll" role="menu" aria-label="Adicionar ao dispositivo">
                  <div className="chat-menu__title">Adicionar ao dispositivo</div>
                  {visibleSuggestions.map(suggestion => (
                    <button
                      key={suggestion.text}
                      type="button"
                      role="menuitem"
                      className="chat-menu__item"
                      onClick={() => triggerQuickActionIfAvailable(
                        quickActionAvailability,
                        () => setWidgetMenuOpen(false),
                        () => { void handleQuickAction(suggestion.quickAction, suggestion.text) },
                      )}
                    >
                      <span className="chat-menu__icon" aria-hidden="true">{SUGGESTION_ICONS[suggestion.icon] ?? suggestion.icon}</span>
                      {suggestion.text}
                    </button>
                  ))}
                </div>
              )}
            </div>
            {slashOptions.length > 0 ? (
              <div className="chat-menu chat-menu--slash" role="listbox" aria-label="Comandos">
                <div className="chat-menu__title">Atalhos · ↑↓ escolhe, Enter completa</div>
                {slashOptions.map(command => (
                  <button
                    key={command.name}
                    type="button"
                    role="option"
                    aria-selected={command === highlighted}
                    className="chat-menu__item"
                    onMouseDown={event => event.preventDefault()}
                    onMouseEnter={() => setSlashIndex(slashOptions.indexOf(command))}
                    onClick={() => completeCommand(command.name)}
                  >
                    <SlashIcon command={command} />
                    <span className="chat-menu__command">
                      <strong>{command.usage}</strong>
                      <span>{command.description}</span>
                    </span>
                  </button>
                ))}
              </div>
            ) : slash && (
              <div className="chat-menu chat-menu--slash chat-menu--hint" role="status">
                <div className="chat-menu__item" aria-disabled="true">
                  <SlashIcon command={slash.command} />
                  <span className="chat-menu__command">
                    <strong>{slash.command.name}</strong>
                    <span>{slashHint ?? `Escreva depois do comando: ${slash.command.usage}`}</span>
                  </span>
                </div>
              </div>
            )}
            <input
              ref={inputRef}
              className="chat-input chat-composer__input"
              name="chat_prompt"
              aria-label="Mensagem para o assistente"
              autoComplete="off"
              value={promptInput}
              onChange={e => { setPromptInput(e.target.value); setSlashIndex(0) }}
              onKeyDown={e => {
                if (slashOptions.length > 0 && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
                  e.preventDefault()
                  const step = e.key === 'ArrowDown' ? 1 : -1
                  setSlashIndex((slashOptions.indexOf(highlighted) + step + slashOptions.length) % slashOptions.length)
                  return
                }
                // Enter ou Tab completa "/sk" para "/skin " antes de enviar qualquer coisa. Um
                // comando que precisa de texto também só completa: sozinho ele não faz nada.
                if ((e.key === 'Enter' || e.key === 'Tab') && highlighted
                  && (promptInput.toLowerCase() !== highlighted.name || highlighted.needsText)) {
                  e.preventDefault()
                  completeCommand(highlighted.name)
                  return
                }
                if (e.key === 'Enter' && !e.nativeEvent.isComposing && canSubmit) {
                  e.preventDefault()
                  submitPrompt()
                  // Focus back on the next tick in case anything steals it
                  setTimeout(() => inputRef.current?.focus(), 0)
                }
              }}
              disabled={!connected}
              placeholder={connected ? 'Descreva o que deseja no dispositivo… (digite / para atalhos)' : 'Aguardando o Nexus Core…'}
            />
            <ChatModelPicker connected={connected} />
            {isGenerating ? (
              <button
                type="button"
                className="chat-send chat-send--stop"
                onClick={handleStop}
                aria-label="Cancelar geração"
                title="Cancelar geração"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
                  <rect x="4" y="4" width="16" height="16" rx="3.5" fill="currentColor" />
                </svg>
              </button>
            ) : (
              <button
                type="button"
                className={`chat-send${canSubmit ? ' chat-send--ready' : ''}`}
                onClick={submitPrompt}
                disabled={!canSubmit}
                aria-label="Enviar mensagem"
                title="Enviar mensagem"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  {/* Nexus send: paper plane rebalanced to the optical center, with a diamond node beading the fold. */}
                  <path d="M21 3.5 14 21l-3.6-8L3 9.7 21 3.5Z" />
                  <path d="M21 3.5 10.4 13" />
                  <path d="M16.2 6.3l1.5 1.5-1.5 1.5-1.5-1.5Z" fill="currentColor" stroke="none" />
                </svg>
              </button>
            )}
          </div>
          <div className="chat__disclaimer">Nexus pode cometer erros. Confira respostas importantes.</div>
        </div>
      </div>
    </div>
  )
}
