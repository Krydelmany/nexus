import React, { Suspense, lazy, useMemo, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import type { Components } from 'react-markdown'
import rehypeRaw from 'rehype-raw'
import remarkGfm from 'remark-gfm'
import { useTheme } from '../../contexts/ThemeContext'
import type { Theme } from '../../themes'

const SyntaxHighlightedCode = lazy(() => import('./SyntaxHighlightedCode'))

function CodeBlock({ children, language }: { children: React.ReactNode; language: string }) {
  const { T, themeKey } = useTheme()
  const [copied, setCopied] = useState(false)
  const code = String(children).replace(/\n$/, '')

  const handleCopy = () => {
    void navigator.clipboard.writeText(code)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', margin: '16px 0', borderRadius: 8, overflow: 'hidden', border: `1px solid ${T.border}`, background: themeKey.startsWith('dark') ? '#0d1117' : '#f6f8fa' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 12px', borderBottom: `1px solid ${T.border}`, background: themeKey.startsWith('dark') ? 'rgba(255,255,255,0.03)' : 'rgba(0,0,0,0.03)' }}>
        <span style={{ fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, textTransform: 'lowercase' }}>{language}</span>
        <button onClick={handleCopy} style={{ display: 'flex', alignItems: 'center', gap: 6, background: 'none', border: 'none', color: copied ? T.green : T.t3, cursor: 'pointer', fontSize: 'calc(11px * var(--ui-scale, 1))', fontFamily: T.sans, transition: 'color 0.2s', padding: 0 }}>
          {copied ? (
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
          ) : (
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
          )}
          {copied ? 'Copiado' : 'Copiar'}
        </button>
      </div>
      <div style={{ padding: '12px 16px', overflowX: 'auto' }}>
        <Suspense
          fallback={(
            <pre
              data-syntax-loading="true"
              style={{
                margin: 0,
                color: themeKey.startsWith('dark') ? '#d4d4d4' : T.t2,
                fontFamily: T.sans,
                fontSize: 'calc(13px * var(--ui-scale, 1))',
                lineHeight: 1.5,
                whiteSpace: 'pre',
              }}
            >
              <code className={`language-${language}`}>{code}</code>
            </pre>
          )}
        >
          <SyntaxHighlightedCode code={code} language={language} fontFamily={T.mono} />
        </Suspense>
      </div>
    </div>
  )
}

function FlowText({ children }: { children: React.ReactNode }): React.ReactNode {
  if (typeof children === 'string') {
    return children.split(/(\s+)/).map((word, index) => {
      if (!word) return null
      if (!word.trim()) return <span key={index}>{word}</span>
      return <span key={index} className="flow-token">{word}</span>
    })
  }
  if (Array.isArray(children)) {
    return children.map((child, index) => (
      <React.Fragment key={index}><FlowText>{child}</FlowText></React.Fragment>
    ))
  }
  return children
}

function isCheckedTask(children: React.ReactNode): boolean {
  return React.Children.toArray(children).some(child => (
    React.isValidElement<{ type?: string; checked?: boolean }>(child)
    && child.props.type === 'checkbox'
    && Boolean(child.props.checked)
  ))
}

function createMarkdownComponents(T: Theme, animateText: boolean): Components {
  const content = (children: React.ReactNode) => (
    animateText ? <FlowText>{children}</FlowText> : children
  )

  return {
    p: ({ children }) => <p style={{ margin: '0 0 16px', lineHeight: 1.7, color: T.t1 }}>{content(children)}</p>,
    strong: ({ children }) => <strong style={{ color: T.t1, fontWeight: 600 }}>{content(children)}</strong>,
    ul: ({ className, children }) => (
      <ul
        className={className}
        style={{
          margin: '0 0 14px',
          paddingLeft: className?.includes('contains-task-list') ? 0 : 24,
          listStyleType: className?.includes('contains-task-list') ? 'none' : 'disc',
        }}
      >
        {children}
      </ul>
    ),
    ol: ({ children }) => <ol style={{ margin: '0 0 14px', paddingLeft: 24, listStyleType: 'decimal' }}>{children}</ol>,
    li: ({ node, className, children, ...props }) => {
      void node
      const isTask = className?.includes('task-list-item') ?? false
      const checked = isTask && isCheckedTask(children)

      return (
        <li
          className={className}
          style={{
            color: checked ? T.t4 : T.t1,
            lineHeight: 1.7,
            marginBottom: 8,
            textDecoration: checked ? 'line-through' : 'none',
            listStyleType: isTask ? 'none' : 'inherit',
            display: isTask ? 'flex' : 'list-item',
            alignItems: isTask ? 'center' : 'initial',
            gap: isTask ? 8 : 0,
          }}
          {...props}
        >
          {content(children)}
        </li>
      )
    },
    input: ({ node, type, checked, disabled, ...props }) => {
      void node
      if (type === 'checkbox') {
        return (
          <input
            type="checkbox"
            readOnly
            checked={checked}
            onClick={event => event.preventDefault()}
            style={{ margin: 0, width: 16, height: 16, accentColor: 'var(--accent, #3b82f6)', cursor: 'default' }}
            {...props}
          />
        )
      }
      return <input type={type} checked={checked} disabled={disabled} {...props} />
    },
    code: ({ node, className, children, ...props }) => {
      void node
      const languageMatch = /language-(\w+)/.exec(className ?? '')
      const isBlock = Boolean(languageMatch)
        || (typeof children === 'string' && children.includes('\n'))
        || (Array.isArray(children) && children.some(child => typeof child === 'string' && child.includes('\n')))

      if (isBlock) {
        return <CodeBlock language={languageMatch?.[1] ?? 'text'}>{children}</CodeBlock>
      }
      return (
        <code
          className={className}
          style={{
            fontFamily: T.sans,
            fontSize: 'calc(12px * var(--ui-scale, 1))',
            color: T.cyan,
            background: `${T.cyan}14`,
            borderRadius: 4,
            padding: '2px 6px',
          }}
          {...props}
        >
          {content(children)}
        </code>
      )
    },
    pre: ({ children }) => <>{children}</>,
    h1: ({ children }) => <h1 style={{ fontWeight: 700, fontSize: 'calc(22px * var(--ui-scale, 1))', color: T.t1, margin: '24px 0 12px', letterSpacing: '-0.02em', borderBottom: `1px solid ${T.border}`, paddingBottom: 6 }}>{content(children)}</h1>,
    h2: ({ children }) => <h2 style={{ fontWeight: 600, fontSize: 'calc(18px * var(--ui-scale, 1))', color: T.t1, margin: '20px 0 10px', letterSpacing: '-0.01em' }}>{content(children)}</h2>,
    h3: ({ children }) => <h3 style={{ fontWeight: 600, fontSize: 'calc(15px * var(--ui-scale, 1))', color: T.t1, margin: '16px 0 8px' }}>{content(children)}</h3>,
    h4: ({ children }) => <h4 style={{ fontWeight: 600, fontSize: 'calc(14px * var(--ui-scale, 1))', color: T.t2, margin: '16px 0 8px' }}>{content(children)}</h4>,
    h5: ({ children }) => <h5 style={{ fontWeight: 600, fontSize: 'calc(13px * var(--ui-scale, 1))', color: T.t2, margin: '14px 0 6px' }}>{content(children)}</h5>,
    h6: ({ children }) => <h6 style={{ fontWeight: 600, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t3, margin: '14px 0 6px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>{content(children)}</h6>,
    hr: () => <div style={{ height: 1, background: `linear-gradient(90deg, ${T.t4}, transparent)`, margin: '24px 0', opacity: 0.4 }} />,
    blockquote: ({ children }) => <blockquote style={{ borderLeft: `3px solid ${T.border}`, margin: '0 0 16px', padding: '2px 0 2px 16px', color: T.t2, fontStyle: 'italic' }}>{content(children)}</blockquote>,
    a: ({ children, href }) => <a href={href} style={{ color: 'var(--accent, #3b82f6)', textDecoration: 'none', fontWeight: 500 }} onMouseEnter={event => { event.currentTarget.style.textDecoration = 'underline' }} onMouseLeave={event => { event.currentTarget.style.textDecoration = 'none' }}>{content(children)}</a>,
    table: ({ children }) => <div style={{ overflowX: 'auto', margin: '16px 0' }}><table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'calc(13px * var(--ui-scale, 1))', border: `1px solid ${T.border}` }}>{children}</table></div>,
    thead: ({ children }) => <thead style={{ background: T.s2, borderBottom: `1px solid ${T.border}` }}>{children}</thead>,
    tbody: ({ children }) => <tbody>{children}</tbody>,
    tr: ({ children }) => <tr style={{ borderBottom: `1px solid ${T.border}` }}>{children}</tr>,
    th: ({ children }) => <th style={{ padding: '10px 12px', textAlign: 'left', fontWeight: 600, color: T.t1 }}>{content(children)}</th>,
    td: ({ children }) => <td style={{ padding: '10px 12px', color: T.t1 }}>{content(children)}</td>,
  }
}

export default function MarkdownMessage({
  content,
  animateText = false,
}: {
  content: string
  animateText?: boolean
}) {
  const { T } = useTheme()
  const components = useMemo(
    () => createMarkdownComponents(T, animateText),
    [T, animateText],
  )

  return (
    <ReactMarkdown
      components={components}
      remarkPlugins={[remarkGfm]}
      rehypePlugins={[rehypeRaw]}
    >
      {content}
    </ReactMarkdown>
  )
}
