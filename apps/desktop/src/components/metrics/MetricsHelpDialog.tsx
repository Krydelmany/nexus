import { useCallback, useEffect, useRef } from 'react'
import type { RefObject } from 'react'
import { useTheme } from '../../contexts/ThemeContext'

interface MetricsHelpDialogProps {
  open: boolean
  onClose: () => void
  returnFocusRef: RefObject<HTMLButtonElement | null>
}

const GLOSSARY = [
  ['Média', 'Valor típico calculado pela soma das medições dividida pela quantidade de medições.'],
  ['p95', 'Limite abaixo do qual ficaram 95% das medições; evidencia caudas lentas que a média pode esconder.'],
  ['Autoaprovação', 'Parcela das chamadas válidas que não exigiu confirmação manual segundo a política de governança.'],
  ['Risco', 'Classificação usada para decidir se uma ação pode seguir automaticamente ou precisa de confirmação.'],
  ['Fast path', 'Ação do device executada diretamente, sem uma nova decisão do modelo de IA.'],
  ['Tick', 'Ciclo periódico em que widgets e plugins atualizam seu estado no runtime.'],
  ['API health', 'Resultado e latência das consultas do Nexus a serviços externos.'],
] as const

export function MetricsHelpDialog({ open, onClose, returnFocusRef }: MetricsHelpDialogProps) {
  const { T } = useTheme()
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const dialogRef = useRef<HTMLElement>(null)

  const closeAndRestoreFocus = useCallback(() => {
    onClose()
    requestAnimationFrame(() => returnFocusRef.current?.focus())
  }, [onClose, returnFocusRef])

  useEffect(() => {
    if (!open) return

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        closeAndRestoreFocus()
        return
      }
      if (event.key !== 'Tab') return

      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(
        'button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      )
      if (!focusable || focusable.length === 0) return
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
    const frame = requestAnimationFrame(() => closeButtonRef.current?.focus())
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      cancelAnimationFrame(frame)
    }
  }, [closeAndRestoreFocus, open])

  if (!open) return null

  const style = {
    '--metrics-surface': T.s1,
    '--metrics-surface-raised': T.s2,
    '--metrics-border': T.border,
    '--metrics-border-strong': T.borderV,
    '--metrics-text': T.t1,
    '--metrics-muted': T.t2,
    '--metrics-subdued': T.t2,
    '--metrics-info': T.cyan,
    '--metrics-sans': T.sans,
    '--metrics-mono': T.mono,
  } as React.CSSProperties

  return (
    <div
      className="metrics-help-backdrop"
      style={style}
      onMouseDown={(event) => {
        if (event.currentTarget === event.target) closeAndRestoreFocus()
      }}
    >
      <aside
        ref={dialogRef}
        className="metrics-help-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="metrics-help-title"
      >
        <header className="metrics-help-header">
          <div>
            <span className="metrics-eyebrow">Guia de leitura</span>
            <h2 id="metrics-help-title">Entender as métricas</h2>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            className="metrics-icon-button"
            aria-label="Fechar ajuda"
            onClick={closeAndRestoreFocus}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </header>

        <div className="metrics-help-content">
          <section>
            <h3>Para que serve</h3>
            <p>
              Esta tela resume evidências da operação do Nexus: decisão por IA,
              governança, mudanças de layout, ações no device e dependências externas.
            </p>
          </section>

          <section>
            <h3>Janela observada</h3>
            <p>
              O endpoint considera os últimos 2.000 eventos registrados. Eventos de alta
              frequência, como ticks, podem ocupar uma parcela maior dessa janela.
            </p>
          </section>

          <section>
            <h3>Glossário</h3>
            <dl className="metrics-glossary">
              {GLOSSARY.map(([term, description]) => (
                <div key={term}>
                  <dt>{term}</dt>
                  <dd>{description}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section className="metrics-help-caveat">
            <h3>Como interpretar</h3>
            <p>
              Os números são agregados na mesma janela e não são um rastreamento causal.
              Uma chamada de IA, uma mudança de layout e uma ação do device não devem ser
              lidas automaticamente como partes da mesma transação.
            </p>
          </section>
        </div>
      </aside>
    </div>
  )
}
