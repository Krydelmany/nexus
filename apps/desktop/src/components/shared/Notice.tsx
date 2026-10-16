import type { ReactNode } from 'react'
import './notice.css'

export type NoticeKind = 'success' | 'info' | 'warning' | 'error'

const ICON_PATHS: Record<NoticeKind, ReactNode> = {
  success: <><circle cx="12" cy="12" r="9" /><path d="M8 12.5l2.7 2.7L16 9.5" /></>,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></>,
  warning: <><path d="M12 4l9 16H3L12 4Z" /><path d="M12 10v4M12 17h.01" /></>,
  error: <><circle cx="12" cy="12" r="9" /><path d="M9 9l6 6M15 9l-6 6" /></>,
}

/** O ícone de cada tipo de aviso — compartilhado entre o aviso em linha e o toast. */
export function NoticeIcon({ kind, size = 16 }: { kind: NoticeKind; size?: number }) {
  return (
    <svg
      className="nx-notice__icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {ICON_PATHS[kind]}
    </svg>
  )
}

interface NoticeProps {
  kind: NoticeKind
  children: ReactNode
  /** Para cartões e rodapés estreitos. */
  compact?: boolean
  className?: string
}

/**
 * Aviso em linha: ícone colorido + texto sobre um fundo suave do mesmo tom.
 *
 * Uma convenção só para o resultado de uma ação ("Skin salva", "Não foi possível…"):
 * erro anuncia como alerta, o resto como status. O texto fica na cor normal — só o
 * ícone e o fundo carregam o tom, que lê melhor que texto verde ou vermelho puro.
 */
export function Notice({ kind, children, compact = false, className }: NoticeProps) {
  return (
    <div
      className={['nx-notice', className].filter(Boolean).join(' ')}
      data-kind={kind}
      data-compact={compact || undefined}
      role={kind === 'error' ? 'alert' : 'status'}
    >
      <NoticeIcon kind={kind} size={compact ? 14 : 16} />
      <span className="nx-notice__text">{children}</span>
    </div>
  )
}
