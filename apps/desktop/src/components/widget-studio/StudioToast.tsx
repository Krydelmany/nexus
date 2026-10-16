import { NoticeIcon, type NoticeKind } from '../shared/Notice'

export type ToastKind = Extract<NoticeKind, 'info' | 'success' | 'error'>

export interface ToastMessage {
  key: number
  kind: ToastKind
  text: string
}

/**
 * Aviso de resultado das ações do estúdio.
 *
 * Fica na base do palco (e não na barra de ferramentas) porque é ali que o
 * olho está depois de arrastar/adicionar: some sozinho e pode ser dispensado.
 */
export function StudioToast({
  message,
  onDismiss,
}: {
  message: ToastMessage | null
  onDismiss: () => void
}) {
  if (!message) return null

  return (
    <div className="studio-toast" data-kind={message.kind} role="status" aria-live="polite">
      <NoticeIcon kind={message.kind} />
      <span className="studio-toast__text">{message.text}</span>
      <button
        type="button"
        className="studio-button studio-button--ghost studio-toast__close"
        aria-label="Fechar aviso"
        onClick={onDismiss}
      >
        ×
      </button>
    </div>
  )
}
