import { useEffect, useRef, useState } from 'react'
import type { PendingWidget, AstAnalysis } from '../../types/desktop'

// ---------------------------------------------------------------------------
// Syntax highlight mínimo para Python — sem dependência externa
// ---------------------------------------------------------------------------
const KEYWORDS = /\b(def|return|from|import|if|elif|else|for|in|while|break|and|or|not|True|False|None)\b/g
const STRINGS = /("""[\s\S]*?"""|'''[\s\S]*?'''|"[^"\n]*"|'[^'\n]*')/g
const NUMBERS = /\b(\d+\.?\d*)\b/g
const COMMENTS = /(#.*$)/gm

// ---------------------------------------------------------------------------
// Syntax highlight mínimo para HTML/CSS/JS — sem dependência externa
// ---------------------------------------------------------------------------
const HTML_TAGS = /(&lt;\/?)([a-zA-Z][a-zA-Z0-9-]*)([^&]*?)(\/?&gt;)/g
const HTML_ATTRS = /\b([a-zA-Z-]+)=/g
const HTML_COMMENTS = /(&lt;!--[\s\S]*?--&gt;)/g

function escapeHtml(str: string): string {
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function tokenizeHtml(code: string): React.ReactNode[] {
  const escaped = escapeHtml(code)
  const lines = escaped.split('\n')
  return lines.map((line, li) => {
    // Aplica highlight via dangerouslySetInnerHTML em cada linha
    let highlighted = line
    // Comentários HTML
    highlighted = highlighted.replace(HTML_COMMENTS, '<span style="color:#546e7a">$1</span>')
    // Tags HTML: colorir nome da tag
    highlighted = highlighted.replace(HTML_TAGS, (_, open, tag, attrs, close) => {
      const coloredTag = `<span style="color:#89ddff">${open}</span><span style="color:#f07178">${tag}</span>`
      // Atributos: nome em amarelo
      const coloredAttrs = attrs.replace(HTML_ATTRS, '<span style="color:#ffcb6b">$1</span>=')
      return `${coloredTag}${coloredAttrs}<span style="color:#89ddff">${close}</span>`
    })
    // Strings dentro de aspas (atributos)
    highlighted = highlighted.replace(/"([^"]*)"/g, '<span style="color:#c3e88d">"$1"</span>')
    // Variáveis CSS
    highlighted = highlighted.replace(/(var\(--[a-zA-Z-]+\))/g, '<span style="color:#c792ea">$1</span>')
    // Números CSS
    highlighted = highlighted.replace(/\b(\d+\.?\d*)(px|em|rem|%|s|ms|vh|vw)?\b/g, '<span style="color:#f78c6c">$1$2</span>')

    return <div key={li} dangerouslySetInnerHTML={{ __html: highlighted || '\u00a0' }} />
  })
}

function tokenizePython(code: string): React.ReactNode[] {
  // Divide o código em tokens coloridos preservando newlines
  const lines = code.split('\n')
  return lines.map((line, li) => {
    // Aplica highlight sequencialmente via replace com marcadores temporários
    const spans: Array<{ start: number; end: number; type: string }> = []

    const addSpans = (regex: RegExp, type: string) => {
      let m: RegExpExecArray | null
      const r = new RegExp(regex.source, regex.flags)
      while ((m = r.exec(line)) !== null) {
        // Não sobrepõe spans já registrados
        const overlaps = spans.some(s => m!.index < s.end && m!.index + m![0].length > s.start)
        if (!overlaps) spans.push({ start: m.index, end: m.index + m[0].length, type })
      }
    }

    addSpans(COMMENTS, 'comment')
    addSpans(STRINGS, 'string')
    addSpans(KEYWORDS, 'keyword')
    addSpans(NUMBERS, 'number')
    spans.sort((a, b) => a.start - b.start)

    const nodes: React.ReactNode[] = []
    let cursor = 0
    for (const { start, end, type } of spans) {
      if (cursor < start) nodes.push(line.slice(cursor, start))
      const colors: Record<string, string> = {
        keyword: '#c792ea',
        string: '#c3e88d',
        number: '#f78c6c',
        comment: '#546e7a',
      }
      nodes.push(<span key={start} style={{ color: colors[type] }}>{line.slice(start, end)}</span>)
      cursor = end
    }
    if (cursor < line.length) nodes.push(line.slice(cursor))

    return <div key={li}>{nodes.length > 0 ? nodes : '\u00a0'}</div>
  })
}

// ---------------------------------------------------------------------------
// CheckItem
// ---------------------------------------------------------------------------
function CheckItem({ ok, label }: { ok: boolean; label: string }) {
  return (
    <div className="flex items-center gap-2.5 py-1.5">
      <span style={{
        width: 18, height: 18, borderRadius: 5, flexShrink: 0,
        background: ok ? 'rgba(52,211,153,0.15)' : 'rgba(248,113,113,0.15)',
        border: `1px solid ${ok ? 'rgba(52,211,153,0.35)' : 'rgba(248,113,113,0.35)'}`,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontSize: 'calc(10px * var(--ui-scale, 1))', color: ok ? '#34d399' : '#f87171',
      }}>
        {ok ? '✓' : '✕'}
      </span>
      <span className="text-sm" style={{ color: ok ? 'var(--text-secondary)' : 'var(--error, #f87171)' }}>
        {label}
      </span>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Modal principal
// ---------------------------------------------------------------------------
type Props = {
  action: PendingWidget
  onApprove: () => void
  onReject: () => void
  onRegenerate: (feedback: string) => void
}

export function DynamicPluginReviewModal({ action, onApprove, onReject, onRegenerate }: Props) {
  const [showRegen, setShowRegen] = useState(false)
  const [feedback, setFeedback] = useState('')
  const dialogRef = useRef<HTMLDivElement>(null)
  const returnFocusRef = useRef<HTMLElement | null>(null)
  const onRejectRef = useRef(onReject)

  useEffect(() => {
    onRejectRef.current = onReject
  }, [onReject])

  useEffect(() => {
    returnFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const focusableSelector = 'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
    const frame = requestAnimationFrame(() => dialogRef.current?.querySelector<HTMLElement>(focusableSelector)?.focus())
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onRejectRef.current()
        return
      }
      if (event.key !== 'Tab') return
      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(focusableSelector)
      if (!focusable?.length) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('keydown', handleKeyDown)
      requestAnimationFrame(() => returnFocusRef.current?.focus())
    }
  }, [])

  const isHtml = !!action.dynamicHtml
  const ast = action.astAnalysis as AstAnalysis | undefined
  const allChecksOk = isHtml ? true : (ast ? (ast.ast_precheck && ast.restricted_python) : false)

  const handleRegen = () => {
    if (!feedback.trim()) return
    onRegenerate(feedback.trim())
  }

  return (
    // Backdrop
    <div
      style={{
        position: 'fixed', inset: 0, zIndex: 50,
        background: 'rgba(0,0,0,0.7)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        padding: 24,
        overscrollBehavior: 'contain',
      }}
      onClick={onReject}
    >
      {/* Card — stopPropagation para não fechar ao clicar dentro */}
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="dynamic-plugin-review-title"
        onClick={e => e.stopPropagation()}
        style={{
          width: '100%', maxWidth: 640,
          background: 'var(--surface-1, #111113)',
          border: '1px solid var(--border)',
          borderRadius: 16,
          boxShadow: '0 24px 64px rgba(0,0,0,0.6)',
          display: 'flex', flexDirection: 'column',
          maxHeight: '90vh', overflow: 'hidden',
        }}
      >
        {/* Header */}
        <div style={{
          padding: '16px 20px', borderBottom: '1px solid var(--border)',
          display: 'flex', alignItems: 'center', gap: 10, flexShrink: 0,
        }}>
          <div style={{
            width: 30, height: 30, borderRadius: 8, flexShrink: 0,
            background: 'rgba(var(--accent-rgb, 99,102,241),0.15)',
            border: '1px solid rgba(var(--accent-rgb, 99,102,241),0.25)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--accent, #6366f1)" strokeWidth="1.8">
              <polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" />
            </svg>
          </div>
          <div style={{ flex: 1 }}>
            <div id="dynamic-plugin-review-title" className="text-sm font-medium" style={{ color: 'var(--text-primary)' }}>
              {isHtml ? 'Revisão de Widget HTML' : 'Revisão de Widget Dinâmico'}
            </div>
            <div className="text-xs" style={{ color: 'var(--text-disabled)' }}>
              {action.dynamicDescription || action.actionName}
            </div>
          </div>
          <button
            type="button"
            onClick={onReject}
            aria-label="Fechar revisão"
            className="text-xs px-2 py-1 rounded-md hover:bg-white/5 transition-colors"
            style={{ color: 'var(--text-disabled)' }}
          >
            ✕
          </button>
        </div>

        {/* Corpo scrollável */}
        <div className="nexus-scroll" style={{ flex: 1, overflowY: 'auto', padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: 16 }}>

          {/* Bloco de código */}
          <div>
            <div className="text-[11px] font-medium uppercase tracking-wider mb-2" style={{ color: 'var(--text-disabled)' }}>
              {isHtml ? 'HTML/CSS/JS gerado pelo LLM' : 'Código gerado pelo LLM'}
            </div>
            <pre style={{
              background: '#0c0c0e',
              border: '1px solid var(--border)',
              borderRadius: 10,
              padding: '14px 16px',
              fontFamily: 'var(--font-mono, monospace)',
              fontSize: 'calc(12.5px * var(--ui-scale, 1))',
              lineHeight: 1.65,
              color: '#cdd6f4',
              overflowX: 'auto',
              margin: 0,
            }}>
              {isHtml
                ? tokenizeHtml(action.dynamicHtml ?? '')
                : tokenizePython(action.dynamicCode ?? '')}
            </pre>
          </div>

          {/* Checklist: AST para Python, badge de sandbox para HTML */}
          <div>
            <div className="text-[11px] font-medium uppercase tracking-wider mb-1" style={{ color: 'var(--text-disabled)' }}>
              Análise de segurança
            </div>
            {isHtml ? (
              <div style={{
                background: 'var(--surface-2, #17171a)',
                border: '1px solid var(--border)',
                borderRadius: 10,
                padding: '10px 14px',
                display: 'flex',
                alignItems: 'center',
                gap: 10,
              }}>
                <span style={{
                  width: 18, height: 18, borderRadius: 5, flexShrink: 0,
                  background: 'rgba(52,211,153,0.15)',
                  border: '1px solid rgba(52,211,153,0.35)',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: 'calc(10px * var(--ui-scale, 1))', color: '#34d399',
                }}>✓</span>
                <span className="text-sm" style={{ color: 'var(--text-secondary)' }}>
                  Executa em iframe sandboxado (sem acesso ao DOM pai, rede ou sistema de arquivos)
                </span>
              </div>
            ) : (
              <div style={{
                background: 'var(--surface-2, #17171a)',
                border: '1px solid var(--border)',
                borderRadius: 10,
                padding: '8px 14px',
              }}>
                <CheckItem ok={ast?.ast_precheck ?? false} label="Verificação AST (imports, chamadas bloqueadas, loops infinitos)" />
                <CheckItem ok={ast?.restricted_python ?? false} label="RestrictedPython (compilação em ambiente restrito)" />
              </div>
            )}
          </div>

          {/* Campo de regeneração */}
          {showRegen && (
            <div style={{
              background: 'var(--surface-2, #17171a)',
              border: '1px solid var(--border)',
              borderRadius: 10,
              padding: '12px 14px',
              display: 'flex', flexDirection: 'column', gap: 8,
            }}>
              <label htmlFor="dynamic-regen-feedback" className="text-[11px] font-medium uppercase tracking-wider" style={{ color: 'var(--text-disabled)' }}>
                Feedback para regeneração
              </label>
              <textarea
                id="dynamic-regen-feedback"
                // autoFocus é intencional: o campo acabou de ser revelado pelo botão
                // "Regenerar" (showRegen), então focar o campo novo é o passo esperado.
                autoFocus
                value={feedback}
                onChange={e => setFeedback(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter' && !e.nativeEvent.isComposing && !e.shiftKey) { e.preventDefault(); handleRegen() } }}
                placeholder="Ex: use datetime.date em vez de datetime.datetime, adicione unidade 'dias'"
                rows={3}
                style={{
                  background: 'transparent',
                  border: '1px solid var(--border)',
                  borderRadius: 8,
                  padding: '8px 10px',
                  fontFamily: 'var(--font-sans)',
                  fontSize: 'calc(13px * var(--ui-scale, 1))',
                  color: 'var(--text-primary)',
                  resize: 'vertical',
                }}
              />
              <div style={{ display: 'flex', gap: 6, justifyContent: 'flex-end' }}>
                <button
                  onClick={() => { setShowRegen(false); setFeedback('') }}
                  className="px-3 py-1.5 rounded-lg text-xs transition-colors hover:bg-white/5"
                  style={{ color: 'var(--text-disabled)' }}
                >
                  Cancelar
                </button>
                <button
                  onClick={handleRegen}
                  disabled={!feedback.trim()}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium transition-colors"
                  style={{
                    background: feedback.trim() ? 'rgba(99,102,241,0.2)' : 'transparent',
                    border: '1px solid rgba(99,102,241,0.3)',
                    color: feedback.trim() ? 'var(--accent, #6366f1)' : 'var(--text-disabled)',
                    cursor: feedback.trim() ? 'pointer' : 'not-allowed',
                  }}
                >
                  Enviar feedback
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div style={{
          padding: '12px 20px', borderTop: '1px solid var(--border)',
          display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0,
        }}>
          <button
            onClick={onReject}
            className="px-4 py-2 rounded-lg text-sm transition-colors hover:bg-red-500/10"
            style={{ color: 'var(--error, #f87171)', border: '1px solid rgba(248,113,113,0.2)' }}
          >
            Rejeitar
          </button>

          {!showRegen && (
            <button
              onClick={() => setShowRegen(true)}
              className="px-4 py-2 rounded-lg text-sm transition-colors hover:bg-white/5"
              style={{ color: 'var(--text-secondary)', border: '1px solid var(--border)' }}
            >
              ↺ Regenerar
            </button>
          )}

          <div style={{ flex: 1 }} />

          <button
            onClick={onApprove}
            disabled={!allChecksOk}
            className="px-5 py-2 rounded-lg text-sm font-medium transition-colors"
            style={{
              background: allChecksOk ? 'rgba(52,211,153,0.15)' : 'transparent',
              border: `1px solid ${allChecksOk ? 'rgba(52,211,153,0.35)' : 'var(--border)'}`,
              color: allChecksOk ? '#34d399' : 'var(--text-disabled)',
              cursor: allChecksOk ? 'pointer' : 'not-allowed',
            }}
          >
            ✓ Aprovar e aplicar
          </button>
        </div>
      </div>
    </div>
  )
}
