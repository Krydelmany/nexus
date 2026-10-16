import { useEffect, useRef } from 'react'
import type { CSSProperties, ReactNode, RefObject } from 'react'
import { createPortal } from 'react-dom'
import { DIALOG_FOCUSABLE, isTopDialog, pushDialog, removeDialog, trapTabTarget } from './dialogFocus'
import './dialog.css'

export interface DialogProps {
  onClose: () => void
  /** id do título (o `DialogHeader` usa o mesmo) — vira aria-labelledby. */
  labelledBy: string
  /** Largura máxima do painel em px (centralizado) ou do painel lateral. */
  width?: number
  /** `center` é o modal; `end` é o painel lateral encostado à direita. */
  placement?: 'center' | 'end'
  /** Segura Esc e clique fora: operação em andamento ou decisão que pede escolha explícita. */
  locked?: boolean
  role?: 'dialog' | 'alertdialog'
  /** Quem recebe o foco ao abrir (padrão: `[data-autofocus]`, senão o 1º controle). */
  initialFocusRef?: RefObject<HTMLElement | null>
  /** Quem recebe o foco ao fechar (padrão: o que estava focado ao abrir). */
  returnFocusRef?: RefObject<HTMLElement | null>
  className?: string
  /** Variáveis de CSS do conteúdo (ex.: tokens de uma tela) — vão no painel. */
  style?: CSSProperties
  children: ReactNode
}

/**
 * Casca única dos diálogos do app: painel opaco sobre fundo escurecido e desfocado,
 * foco preso, Esc fecha, foco volta a quem abriu. Cada tela só põe o conteúdo.
 *
 * Renderiza no `body` (portal): `position: fixed` dentro de ancestrais com `transform`
 * ou `backdrop-filter` (o app tem os dois) ancora no ancestral, não na janela.
 */
export function Dialog({
  onClose,
  labelledBy,
  width,
  placement = 'center',
  locked = false,
  role = 'dialog',
  initialFocusRef,
  returnFocusRef,
  className,
  style,
  children,
}: DialogProps) {
  const panelRef = useRef<HTMLDivElement>(null)
  // Sempre a versão mais recente das props, sem reinstalar os listeners a cada render.
  const latest = useRef({ onClose, locked, initialFocusRef, returnFocusRef })
  useEffect(() => {
    latest.current = { onClose, locked, initialFocusRef, returnFocusRef }
  })

  useEffect(() => {
    const token = Symbol('dialog')
    pushDialog(token)
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null

    const frame = requestAnimationFrame(() => {
      const panel = panelRef.current
      const target = latest.current.initialFocusRef?.current
        ?? panel?.querySelector<HTMLElement>('[data-autofocus]')
        ?? panel?.querySelector<HTMLElement>(DIALOG_FOCUSABLE)
        ?? panel
      target?.focus()
    })

    const handleKeyDown = (event: KeyboardEvent) => {
      if (!isTopDialog(token)) return
      if (event.key === 'Escape') {
        event.preventDefault()
        if (!latest.current.locked) latest.current.onClose()
        return
      }
      if (event.key !== 'Tab') return

      const focusable = Array.from(panelRef.current?.querySelectorAll<HTMLElement>(DIALOG_FOCUSABLE) ?? [])
      if (focusable.length === 0) {
        event.preventDefault()
        panelRef.current?.focus()
        return
      }
      const target = trapTabTarget(
        focusable.length,
        focusable.indexOf(document.activeElement as HTMLElement),
        event.shiftKey,
      )
      if (target !== null) {
        event.preventDefault()
        focusable[target].focus()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('keydown', handleKeyDown)
      removeDialog(token)
      const returnTarget = latest.current.returnFocusRef?.current ?? opener
      requestAnimationFrame(() => { if (returnTarget?.isConnected) returnTarget.focus() })
    }
  }, [])

  const panelStyle = width ? { '--nx-dialog-width': `${width}px`, ...style } as CSSProperties : style

  const content = (
    <div
      className="nx-dialog-backdrop"
      data-placement={placement}
      onMouseDown={event => {
        if (event.target === event.currentTarget && !locked) onClose()
      }}
    >
      <div
        ref={panelRef}
        className={['nx-dialog', className].filter(Boolean).join(' ')}
        data-placement={placement}
        role={role}
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        style={panelStyle}
      >
        {children}
      </div>
    </div>
  )

  // Sem DOM (renderToStaticMarkup nos testes) não há portal: renderiza no lugar.
  return typeof document === 'undefined' ? content : createPortal(content, document.body)
}

interface DialogHeaderProps {
  titleId: string
  title: ReactNode
  eyebrow?: ReactNode
  onClose: () => void
  closeLabel?: string
  closeDisabled?: boolean
}

export function DialogHeader({ titleId, title, eyebrow, onClose, closeLabel = 'Fechar', closeDisabled = false }: DialogHeaderProps) {
  return (
    <header className="nx-dialog__header">
      <div className="nx-dialog__heading">
        {eyebrow && <span className="nx-dialog__eyebrow">{eyebrow}</span>}
        <h2 id={titleId} className="nx-dialog__title">{title}</h2>
      </div>
      <button type="button" className="nx-dialog__close" aria-label={closeLabel} onClick={onClose} disabled={closeDisabled}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
    </header>
  )
}

export function DialogBody({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={['nx-dialog__body', 'nexus-scroll', className].filter(Boolean).join(' ')}>{children}</div>
}

export function DialogFooter({ children, className }: { children: ReactNode; className?: string }) {
  return <footer className={['nx-dialog__footer', className].filter(Boolean).join(' ')}>{children}</footer>
}
