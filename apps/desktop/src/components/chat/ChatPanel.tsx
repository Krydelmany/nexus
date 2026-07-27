import React, { Fragment, useRef, useMemo, useState } from 'react'
import type { RefObject } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeRaw from 'rehype-raw'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import type { ChatMessage, PendingWidget, QuickAction, WidgetData, UserProfile } from '../../types/desktop'
import { SUGGESTIONS } from '../../types/desktop'
import { GridPreviewVisual } from './GridPreviewVisual'
import { EmptyStateGreeting } from './EmptyStateGreeting'
import { buildDisplayMessages } from '../../utils/chatMessageFlow'
import { formatChatMessageTime } from '../../utils/chatSession'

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
  handleQuickAction: (qa: QuickAction, label?: string) => Promise<void>
  pendingActions: PendingWidget[]
  approveAction: (id: string, approved: boolean) => Promise<void>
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

type CodeBlockProps = React.ComponentPropsWithoutRef<'code'> & {
  children?: React.ReactNode
  match?: RegExpExecArray | null
}

function CodeBlock({ children, className, match, style: codeStyle, ...props }: CodeBlockProps) {
  void className
  const { T, themeKey } = useTheme()
  const [copied, setCopied] = useState(false)
  const language = match ? match[1] : 'text'
  
  const handleCopy = () => {
    navigator.clipboard.writeText(String(children).replace(/\n$/, ''))
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', margin: '16px 0', borderRadius: 8, overflow: 'hidden', border: `1px solid ${T.border}`, background: themeKey.startsWith('dark') ? '#0d1117' : '#f6f8fa' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 12px', borderBottom: `1px solid ${T.border}`, background: themeKey.startsWith('dark') ? 'rgba(255,255,255,0.03)' : 'rgba(0,0,0,0.03)' }}>
        <span style={{ fontFamily: T.mono, fontSize: 11, color: T.t3, textTransform: 'lowercase' }}>{language}</span>
        <button onClick={handleCopy} style={{ display: 'flex', alignItems: 'center', gap: 6, background: 'none', border: 'none', color: copied ? T.green : T.t3, cursor: 'pointer', fontSize: 11, fontFamily: T.sans, transition: 'color 0.2s', padding: 0 }}>
          {copied ? (
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
          ) : (
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
          )}
          {copied ? 'Copiado' : 'Copiar'}
        </button>
      </div>
      <div style={{ padding: '12px 16px', overflowX: 'auto' }}>
        <SyntaxHighlighter
          style={vscDarkPlus as { [key: string]: React.CSSProperties }}
          language={language}
          PreTag="div"
          customStyle={{ margin: 0, padding: 0, background: 'transparent', fontSize: 13, fontFamily: T.mono, ...codeStyle }}
          {...props}
        >
          {String(children).replace(/\n$/, '')}
        </SyntaxHighlighter>
      </div>
    </div>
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
  const [showScrollDown, setShowScrollDown] = useState(false)

  const activeNamespaces = new Set(deviceWidgets.map(w => w._source_plugin ?? w.type))
  const displayMessages = buildDisplayMessages(chatHistory, streamingContent, streamingMessageId)

  // Memoize markdown components so they don't remount on every stream frame
  const mdComponents = useMemo<Components>(() => ({
    p: ({ children }) => <p style={{ margin: '0 0 14px', lineHeight: 1.6, color: T.t2 }}>{children}</p>,
    strong: ({ children }) => <strong style={{ color: T.t1, fontWeight: 600 }}>{children}</strong>,
    ul: ({ className, children }) => <ul className={className} style={{ margin: '0 0 14px', paddingLeft: className?.includes('contains-task-list') ? 0 : 24, listStyleType: className?.includes('contains-task-list') ? 'none' : 'disc' }}>{children}</ul>,
    ol: ({ children }) => <ol style={{ margin: '0 0 14px', paddingLeft: 24, listStyleType: 'decimal' }}>{children}</ol>,
    li: ({ className, children, ...props }) => {
      const isTask = className?.includes('task-list-item')
      let isChecked = false
      if (isTask && Array.isArray(children)) {
        const checkbox = children.find(child => React.isValidElement<{ type?: string; checked?: boolean }>(child) && child.props.type === 'checkbox')
        if (checkbox && checkbox.props.checked) isChecked = true
      }
      return (
        <li className={className} style={{ 
          color: isChecked ? T.t4 : T.t2, 
          lineHeight: 1.6, 
          marginBottom: 6,
          textDecoration: isChecked ? 'line-through' : 'none',
          listStyleType: isTask ? 'none' : 'inherit',
          display: isTask ? 'flex' : 'list-item',
          alignItems: isTask ? 'center' : 'initial',
          gap: isTask ? 8 : 0
        }} {...props}>
          {children}
        </li>
      )
    },
    input: ({ type, checked, ...props }) => {
      if (type === 'checkbox') {
        const { disabled, ...rest } = props
        void disabled
        return <input type="checkbox" readOnly checked={checked} onClick={e => e.preventDefault()} style={{ margin: 0, width: 16, height: 16, accentColor: 'var(--accent, #3b82f6)', cursor: 'default' }} {...rest} />
      }
      return <input type={type} {...props} />
    },
    code: ({ node, className, children, ...props }) => {
      void node
      const isBlock = /language-(\w+)/.test(className || '') || (typeof children === 'string' && children.includes('\n')) || (Array.isArray(children) && children.some(c => typeof c === 'string' && c.includes('\n')))
      const match = /language-(\w+)/.exec(className || '')
      if (isBlock) {
        return <CodeBlock className={className} match={match} {...props}>{children}</CodeBlock>
      }
      return <code style={{ fontFamily: T.mono, fontSize: 12, color: T.cyan, background: `${T.cyan}14`, borderRadius: 4, padding: '2px 6px' }} {...props}>{children}</code>
    },
    pre: ({ children }) => <>{children}</>,
    h1: ({ children }) => <h1 style={{ fontWeight: 700, fontSize: 22, color: T.t1, margin: '24px 0 12px', letterSpacing: '-0.02em', borderBottom: `1px solid ${T.border}`, paddingBottom: 6 }}>{children}</h1>,
    h2: ({ children }) => <h2 style={{ fontWeight: 600, fontSize: 18, color: T.t1, margin: '20px 0 10px', letterSpacing: '-0.01em' }}>{children}</h2>,
    h3: ({ children }) => <h3 style={{ fontWeight: 600, fontSize: 15, color: T.t1, margin: '16px 0 8px' }}>{children}</h3>,
    h4: ({ children }) => <h4 style={{ fontWeight: 600, fontSize: 14, color: T.t2, margin: '16px 0 8px' }}>{children}</h4>,
    h5: ({ children }) => <h5 style={{ fontWeight: 600, fontSize: 13, color: T.t2, margin: '14px 0 6px' }}>{children}</h5>,
    h6: ({ children }) => <h6 style={{ fontWeight: 600, fontSize: 12, color: T.t3, margin: '14px 0 6px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>{children}</h6>,
    hr: () => <div style={{ height: 1, background: `linear-gradient(90deg, ${T.t4}, transparent)`, margin: '24px 0', opacity: 0.4 }} />,
    blockquote: ({ children }) => <blockquote style={{ borderLeft: `3px solid ${T.border}`, margin: '0 0 14px', padding: '2px 0 2px 16px', color: T.t3, fontStyle: 'italic' }}>{children}</blockquote>,
    a: ({ children, href }) => <a href={href} style={{ color: 'var(--accent, #3b82f6)', textDecoration: 'none', fontWeight: 500 }} onMouseEnter={e => e.currentTarget.style.textDecoration='underline'} onMouseLeave={e => e.currentTarget.style.textDecoration='none'}>{children}</a>,
    table: ({ children }) => <div style={{ overflowX: 'auto', margin: '16px 0' }}><table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, border: `1px solid ${T.border}` }}>{children}</table></div>,
    thead: ({ children }) => <thead style={{ background: T.s2, borderBottom: `1px solid ${T.border}` }}>{children}</thead>,
    tbody: ({ children }) => <tbody>{children}</tbody>,
    tr: ({ children }) => <tr style={{ borderBottom: `1px solid ${T.border}` }}>{children}</tr>,
    th: ({ children }) => <th style={{ padding: '10px 12px', textAlign: 'left', fontWeight: 600, color: T.t1 }}>{children}</th>,
    td: ({ children }) => <td style={{ padding: '10px 12px', color: T.t2 }}>{children}</td>,
  }), [T])

  const mdStreamingComponents = useMemo<Components>(() => ({
    p: ({ children }) => <p style={{ margin: '0 0 14px', lineHeight: 1.6, color: T.t2 }}><FlowText>{children}</FlowText></p>,
    strong: ({ children }) => <strong style={{ color: T.t1, fontWeight: 600 }}><FlowText>{children}</FlowText></strong>,
    ul: ({ className, children }) => <ul className={className} style={{ margin: '0 0 14px', paddingLeft: className?.includes('contains-task-list') ? 0 : 24, listStyleType: className?.includes('contains-task-list') ? 'none' : 'disc' }}>{children}</ul>,
    ol: ({ children }) => <ol style={{ margin: '0 0 14px', paddingLeft: 24, listStyleType: 'decimal' }}>{children}</ol>,
    li: ({ className, children, ...props }) => {
      const isTask = className?.includes('task-list-item')
      let isChecked = false
      if (isTask && Array.isArray(children)) {
        const checkbox = children.find(child => React.isValidElement<{ type?: string; checked?: boolean }>(child) && child.props.type === 'checkbox')
        if (checkbox && checkbox.props.checked) isChecked = true
      }
      return (
        <li className={className} style={{ 
          color: isChecked ? T.t4 : T.t2, 
          lineHeight: 1.6, 
          marginBottom: 6,
          textDecoration: isChecked ? 'line-through' : 'none',
          listStyleType: isTask ? 'none' : 'inherit',
          display: isTask ? 'flex' : 'list-item',
          alignItems: isTask ? 'center' : 'initial',
          gap: isTask ? 8 : 0
        }} {...props}>
          <FlowText>{children}</FlowText>
        </li>
      )
    },
    input: ({ type, checked, ...props }) => {
      if (type === 'checkbox') {
        const { disabled, ...rest } = props
        void disabled
        return <input type="checkbox" readOnly checked={checked} onClick={e => e.preventDefault()} style={{ margin: 0, width: 16, height: 16, accentColor: 'var(--accent, #3b82f6)', cursor: 'default' }} {...rest} />
      }
      return <input type={type} {...props} />
    },
    code: ({ node, className, children, ...props }) => {
      void node
      const isBlock = /language-(\w+)/.test(className || '') || (typeof children === 'string' && children.includes('\n')) || (Array.isArray(children) && children.some(c => typeof c === 'string' && c.includes('\n')))
      const match = /language-(\w+)/.exec(className || '')
      if (isBlock) {
        return <CodeBlock className={className} match={match} {...props}>{children}</CodeBlock>
      }
      return <code style={{ fontFamily: T.mono, fontSize: 12, color: T.cyan, background: `${T.cyan}14`, borderRadius: 4, padding: '2px 6px' }} {...props}><FlowText>{children}</FlowText></code>
    },
    pre: ({ children }) => <>{children}</>,
    h1: ({ children }) => <h1 style={{ fontWeight: 700, fontSize: 22, color: T.t1, margin: '24px 0 12px', letterSpacing: '-0.02em', borderBottom: `1px solid ${T.border}`, paddingBottom: 6 }}><FlowText>{children}</FlowText></h1>,
    h2: ({ children }) => <h2 style={{ fontWeight: 600, fontSize: 18, color: T.t1, margin: '20px 0 10px', letterSpacing: '-0.01em' }}><FlowText>{children}</FlowText></h2>,
    h3: ({ children }) => <h3 style={{ fontWeight: 600, fontSize: 15, color: T.t1, margin: '16px 0 8px' }}><FlowText>{children}</FlowText></h3>,
    h4: ({ children }) => <h4 style={{ fontWeight: 600, fontSize: 14, color: T.t2, margin: '16px 0 8px' }}><FlowText>{children}</FlowText></h4>,
    h5: ({ children }) => <h5 style={{ fontWeight: 600, fontSize: 13, color: T.t2, margin: '14px 0 6px' }}><FlowText>{children}</FlowText></h5>,
    h6: ({ children }) => <h6 style={{ fontWeight: 600, fontSize: 12, color: T.t3, margin: '14px 0 6px', textTransform: 'uppercase', letterSpacing: '0.05em' }}><FlowText>{children}</FlowText></h6>,
    hr: () => <div style={{ height: 1, background: `linear-gradient(90deg, ${T.t4}, transparent)`, margin: '24px 0', opacity: 0.4 }} />,
    blockquote: ({ children }) => <blockquote style={{ borderLeft: `3px solid ${T.border}`, margin: '0 0 14px', padding: '2px 0 2px 16px', color: T.t3, fontStyle: 'italic' }}><FlowText>{children}</FlowText></blockquote>,
    a: ({ children, href }) => <a href={href} style={{ color: 'var(--accent, #3b82f6)', textDecoration: 'none', fontWeight: 500 }} onMouseEnter={e => e.currentTarget.style.textDecoration='underline'} onMouseLeave={e => e.currentTarget.style.textDecoration='none'}><FlowText>{children}</FlowText></a>,
    table: ({ children }) => <div style={{ overflowX: 'auto', margin: '16px 0' }}><table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, border: `1px solid ${T.border}` }}>{children}</table></div>,
    thead: ({ children }) => <thead style={{ background: T.s2, borderBottom: `1px solid ${T.border}` }}>{children}</thead>,
    tbody: ({ children }) => <tbody>{children}</tbody>,
    tr: ({ children }) => <tr style={{ borderBottom: `1px solid ${T.border}` }}>{children}</tr>,
    th: ({ children }) => <th style={{ padding: '10px 12px', textAlign: 'left', fontWeight: 600, color: T.t1 }}><FlowText>{children}</FlowText></th>,
    td: ({ children }) => <td style={{ padding: '10px 12px', color: T.t2 }}><FlowText>{children}</FlowText></td>,
  }), [T])


  const visibleSuggestions = SUGGESTIONS.filter(s => {
    const ns = SUGGESTION_NAMESPACE[s.text]
    return !ns || !activeNamespaces.has(ns)
  })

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
            onClick={clearChatHistory}
            title="Limpar Histórico"
            style={{
              pointerEvents: 'auto',
              width: 32,
              height: 32,
              borderRadius: 8,
              background: themeKey.startsWith('dark') ? 'rgba(0,0,0,0.85)' : 'rgba(255,255,255,0.9)',
              border: `1px solid ${T.spec}`, 
              color: T.t4,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              cursor: 'pointer',
              flexShrink: 0,
              backdropFilter: 'blur(32px)',
              WebkitBackdropFilter: 'blur(32px)',
              boxShadow: '0 4px 20px rgba(0,0,0,0.4), 0 0 0 1px rgba(255,255,255,0.05)',
              transition: 'all 0.2s',
            }}
            onMouseEnter={e => { e.currentTarget.style.color = '#FFFFFF'; e.currentTarget.style.background = T.rose; e.currentTarget.style.borderColor = T.rose; e.currentTarget.style.boxShadow = `0 4px 20px ${T.rose}40` }}
            onMouseLeave={e => { e.currentTarget.style.color = T.t4; e.currentTarget.style.background = themeKey.startsWith('dark') ? 'rgba(0,0,0,0.85)' : 'rgba(255,255,255,0.9)'; e.currentTarget.style.borderColor = T.spec; e.currentTarget.style.boxShadow = '0 4px 20px rgba(0,0,0,0.4), 0 0 0 1px rgba(255,255,255,0.05)' }}
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 6h18" />
              <path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2" />
            </svg>
          </button>
          </div>
        </div>
      )}

      {/* Messages */}
      <div
        style={{
          flex: 1,
          padding: '20px 24px 20px', 
          display: 'flex',
          flexDirection: 'column',
          gap: 14,
        }}
      >
        
        {chatHistory.length === 0 && !isGenerating && !streamingContent && (
          <EmptyStateGreeting
            name={activeProfile?.name?.split(' ')[0] || 'Giovani'}
            onSendPrompt={text => { if (connected) handleSend(text) }}
          />
        )}

        {displayMessages.map((m, i) => (
          <Fragment key={m.id ?? `history-${i}`}>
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
              animation: 'msgInSpring 0.5s cubic-bezier(0.16,1,0.3,1) both',
              animationDelay: `${i * 0.03}s`,
            }}
          >
            {/* Sender label */}
            {m.role === 'model' && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 2, marginBottom: 2 }}>
                <NexusLogo size={12} color={T.violet2} thinking={m.isStreaming} />
                <span style={{ fontFamily: T.mono, fontSize: 10, color: T.t3, letterSpacing: '0.14em' }}>NEXUS</span>
              </div>
            )}
            {m.role === 'user' && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginRight: 2, marginBottom: 2 }}>
                <span style={{ fontFamily: T.mono, fontSize: 10, color: T.t4, letterSpacing: '0.14em', textTransform: 'uppercase' }}>{activeProfile ? activeProfile.name : 'USER // ROOT'}</span>
                {formatChatMessageTime(m.timestamp) && (
                  <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4, opacity: 0.5 }}>
                    {formatChatMessageTime(m.timestamp)}
                  </span>
                )}
              </div>
            )}

            {/* Message body */}
            {m.role === 'user' ? (
              <div style={{
                padding: '10px 14px',
                borderRadius: '18px 18px 4px 18px',
                background: T.violet,
                border: 'none',
                fontFamily: T.sans,
                fontSize: 13,
                color: T.violetT,
                lineHeight: 1.5,
                boxShadow: '0 1px 3px rgba(0,0,0,0.2)',
              }}>
                {m.content}
              </div>

            ) : m.isStreaming ? (
              <div className="streaming-content" style={{ fontFamily: T.sans, fontSize: 13, color: T.t2, lineHeight: 1.6 }}>
                <ReactMarkdown components={mdStreamingComponents} remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeRaw]}>
                  {m.content}
                </ReactMarkdown>
              </div>

            ) : m.isError ? (
              <div style={{ fontFamily: T.sans, fontSize: 14, color: T.rose, lineHeight: 1.6 }}>
                {m.content}
                {m.gridPreview && <div style={{ marginTop: 8 }}><GridPreviewVisual gridPreview={m.gridPreview} T={T} /></div>}
              </div>

            ) : m.type === 'widget' ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {m.content && m.content.trim() !== m.widgetName?.trim() && (
                  <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t1, lineHeight: 1.6 }}>
                    {m.content}
                  </div>
                )}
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
                ) : (
                  // Resolvido ou auto-aprovado (sem pendingId) — mesmo estado visual
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, opacity: 0.6 }}>
                      <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t2 }}>✓ {m.widgetName}</div>
                    </div>
                    {m.gridPreview && <GridPreviewVisual gridPreview={m.gridPreview} T={T} />}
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
                  fontFamily: T.sans, fontSize: 13, lineHeight: 1.5,
                  color: m.variant === 'success' ? T.t3 : m.variant === 'error' ? T.amber : m.variant === 'warning' ? T.t3 : m.variant === 'muted' ? T.t4 : T.t4,
                }}>
                  {m.content}
                </span>
              </span>
            ) : (
              // Standard AI text response — render with Markdown
              <div style={{ fontFamily: T.sans, fontSize: 13, color: T.t2, lineHeight: 1.6 }}>
                <ReactMarkdown components={mdComponents} remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeRaw]}>
                  {m.content}
                </ReactMarkdown>
              </div>
            )}
          </div>
          </Fragment>
        ))}

        {/* Loading state — só aparece quando não há texto em streaming */}
        {isGenerating && !streamingContent && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 2, alignSelf: 'flex-start', animation: 'msgInSpring 0.4s ease both' }}>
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

      {/* Sticky Input Area */}
      <div style={{ 
        position: 'sticky', 
        bottom: 0, 
        zIndex: 20, 
        padding: '0 24px 20px', 
        background: themeKey.startsWith('dark') ? 'linear-gradient(to bottom, rgba(0,0,0,0) 0%, rgba(0,0,0,0.7) 40%, rgba(0,0,0,1) 100%)' : 'linear-gradient(to bottom, rgba(255,255,255,0) 0%, rgba(255,255,255,0.8) 40%, rgba(255,255,255,1) 100%)',
        display: 'flex',
        flexDirection: 'column',
      }}>
        {showScrollDown && (
          <button
            onClick={() => chatEndRef.current?.closest('.nscroll')?.scrollTo({ top: 999999, behavior: 'smooth' })}
            title="Descer para o final"
            style={{
              position: 'absolute',
              bottom: '100%',
              right: 24,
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
            onMouseEnter={e => { e.currentTarget.style.color = T.cyan; e.currentTarget.style.transform = 'scale(1.05)' }}
            onMouseLeave={e => { e.currentTarget.style.color = T.t1; e.currentTarget.style.transform = 'none' }}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M6 9l6 6 6-6"/>
            </svg>
          </button>
        )}
        {/* Quick action chips */}
        {chatHistory.length > 0 && (
          <div style={{ paddingBottom: 10, flexShrink: 0 }}>
          <div className="nscroll" style={{ display: 'flex', gap: 5, overflowX: 'auto', paddingBottom: 2 }}>
          {visibleSuggestions.map(s => (
            <button
              key={s.text}
              onClick={() => handleQuickAction(s.quickAction, s.text)}
              disabled={isGenerating}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 5,
                padding: '5px 11px',
                borderRadius: 20,
                background: themeKey.startsWith('dark') ? 'rgba(20, 20, 22, 0.85)' : 'rgba(255, 255, 255, 0.9)',
                backdropFilter: 'blur(24px)',
                WebkitBackdropFilter: 'blur(24px)',
                border: `1px solid ${T.border}`,
                boxShadow: `0 4px 12px rgba(0,0,0,0.15), inset 0 1px 0 rgba(255,255,255,0.05)`,
                color: T.t3,
                cursor: isGenerating ? 'not-allowed' : 'pointer',
                whiteSpace: 'nowrap',
                fontFamily: T.sans,
                fontSize: 11,
                opacity: isGenerating ? 0.5 : 1,
                transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
              }}
              onMouseEnter={e => {
                if (!isGenerating) {
                  e.currentTarget.style.color = T.t1;
                  e.currentTarget.style.borderColor = T.spec;
                  e.currentTarget.style.background = themeKey.startsWith('dark') ? 'rgba(40, 40, 44, 0.95)' : 'rgba(255,255,255,1)';
                  const ic = e.currentTarget.querySelector('.chip-ic') as HTMLElement | null;
                  if (ic) ic.style.color = T.cyan;
                }
              }}
              onMouseLeave={e => {
                if (!isGenerating) {
                  e.currentTarget.style.color = T.t3;
                  e.currentTarget.style.borderColor = T.border;
                  e.currentTarget.style.background = themeKey.startsWith('dark') ? 'rgba(20, 20, 22, 0.85)' : 'rgba(255, 255, 255, 0.9)';
                  const ic = e.currentTarget.querySelector('.chip-ic') as HTMLElement | null;
                  if (ic) ic.style.color = T.t3;
                }
              }}
            >
              <span className="chip-ic" style={{ display: 'flex', alignItems: 'center', color: T.t3, transition: 'color 0.2s' }}>
                {SUGGESTION_ICONS[s.icon] ?? s.icon}
              </span>
              {s.text}
            </button>
          ))}
          </div>
          </div>
        )}

        {/* Input */}
      <div style={{ flexShrink: 0 }}>
        <div
          className="input-focus"
          style={{
            display: 'flex',
            gap: 8,
            alignItems: 'center',
            background: T.s2,
            backdropFilter: 'blur(12px)',
            border: `1px solid ${T.border}`,
            borderRadius: 16,
            padding: '6px 10px 6px 16px',
            transition: 'all 0.3s cubic-bezier(0.16, 1, 0.3, 1)',
            boxShadow: `0 4px 24px rgba(0,0,0,0.2), inset 0 1px 0 rgba(255,255,255,0.05)`,
          }}
        >
          <input
            ref={inputRef}
            className="chat-input"
            value={promptInput}
            onChange={e => setPromptInput(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                e.preventDefault()
                handleSend()
                // Focus back on the next tick in case anything steals it
                setTimeout(() => inputRef.current?.focus(), 0)
              }
            }}
            disabled={!connected}
            placeholder={connected ? 'Descreva o que deseja no dispositivo...' : 'Sem conexão com o servidor...'}
            style={{
              flex: 1,
              background: 'none',
              border: 'none',
              outline: 'none',
              fontFamily: T.sans,
              fontSize: 14,
              color: T.t1,
              padding: '9px 0',
              cursor: connected ? (isGenerating ? 'default' : 'text') : 'not-allowed',
              transition: 'color 0.2s',
            }}
          />
          {isGenerating ? (
            <button
              className="tactile-btn"
              onClick={handleStop}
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
              onClick={() => handleSend()}
              disabled={!connected || !promptInput.trim()}
              style={{
                width: 40,
                height: 40,
                borderRadius: 10,
                background: promptInput.trim() ? T.violet : T.s4,
                border: `1px solid ${promptInput.trim() ? 'rgba(255,255,255,0.1)' : 'transparent'}`,
                boxShadow: promptInput.trim() ? '0 2px 8px rgba(0,0,0,0.3), inset 0 1px 0 rgba(255,255,255,0.15)' : 'none',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: !promptInput.trim() ? 'not-allowed' : 'pointer',
                flexShrink: 0,
                transition: 'all 0.3s cubic-bezier(0.16, 1, 0.3, 1)',
                transform: promptInput.trim() ? 'scale(1)' : 'scale(0.95)',
              }}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ transform: promptInput.trim() ? 'translateX(1px)' : 'none', transition: 'transform 0.2s' }}>
                <line x1="22" y1="2" x2="11" y2="13" />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
            </button>
          )}
        </div>
      </div>
      </div>
    </div>
  )
}

// Subcomponent para animar tokens (estilo FlowToken)
function FlowText({ children }: { children: React.ReactNode }): React.ReactNode {
  if (typeof children === 'string') {
    return children.split(/(\s+)/).map((word, i) => {
      if (!word) return null
      if (!word.trim()) return <span key={i}>{word}</span>
      return <span key={i} className="flow-token">{word}</span>
    })
  }
  if (Array.isArray(children)) {
    return children.map((child, i) => <React.Fragment key={i}><FlowText>{child}</FlowText></React.Fragment>)
  }
  return children
}
