import { useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { Dialog, DialogFooter, DialogHeader } from './Dialog'

interface ConfirmDialogProps {
  title: string
  description: ReactNode
  confirmLabel: string
  cancelLabel?: string
  /** `danger` pinta o botão de confirmar de vermelho e deixa o foco inicial em Cancelar. */
  tone?: 'default' | 'danger'
  busy?: boolean
  onConfirm: () => void
  onCancel: () => void
}

/**
 * Confirmação dentro do app — no lugar do `window.confirm`, que abre a janela do
 * navegador, fora do tema, sem como estilizar nem testar.
 *
 * No tom `danger` o foco inicial cai em "Cancelar": Enter por reflexo não destrói nada.
 */
export function ConfirmDialog({
  title,
  description,
  confirmLabel,
  cancelLabel = 'Cancelar',
  tone = 'default',
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const titleId = useId()
  const cancelRef = useRef<HTMLButtonElement>(null)

  return (
    <Dialog
      role="alertdialog"
      width={420}
      labelledBy={titleId}
      locked={busy}
      initialFocusRef={tone === 'danger' ? cancelRef : undefined}
      onClose={onCancel}
    >
      <DialogHeader titleId={titleId} title={title} onClose={onCancel} closeLabel="Fechar" closeDisabled={busy} />
      <div className="nx-dialog__body">
        <p className="nx-dialog__text">{description}</p>
      </div>
      <DialogFooter>
        <button ref={cancelRef} type="button" className="nx-btn" onClick={onCancel} disabled={busy}>
          {cancelLabel}
        </button>
        <button
          type="button"
          className={`nx-btn ${tone === 'danger' ? 'nx-btn--danger' : 'nx-btn--primary'}`}
          onClick={onConfirm}
          disabled={busy}
        >
          {busy ? 'Aguarde…' : confirmLabel}
        </button>
      </DialogFooter>
    </Dialog>
  )
}
