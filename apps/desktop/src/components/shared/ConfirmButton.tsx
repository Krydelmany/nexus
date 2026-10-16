import type { ButtonHTMLAttributes } from 'react'
import { TrashIcon } from './TrashIcon'
import './confirm-button.css'

export type ConfirmButtonVariant = 'block' | 'pill' | 'toolbar'

interface ConfirmButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'type' | 'children'> {
  /** Estado de confirmação — quem usa o botão é o dono dele (cada tela tem o seu timer). */
  armed: boolean
  idleLabel: string
  armedLabel: string
  variant: ConfirmButtonVariant
  iconSize?: number
}

const DEFAULT_ICON_SIZE: Record<ConfirmButtonVariant, number> = { block: 15, pill: 16, toolbar: 14 }

/**
 * Botão destrutivo em duas etapas (limpar conversa, limpar painel, limpar widgets).
 *
 * Um toque arma (vermelho suave, tampa da lixeira aberta, pop), o segundo confirma.
 * O rótulo é texto direto depois do ícone, sem wrapper: é o contrato que os testes
 * de marcação das telas conferem.
 */
export function ConfirmButton({
  armed,
  idleLabel,
  armedLabel,
  variant,
  iconSize,
  className,
  ...rest
}: ConfirmButtonProps) {
  const classes = ['nx-confirm', 'nx-trash-host', `nx-confirm--${variant}`, className].filter(Boolean).join(' ')

  return (
    <button type="button" className={classes} data-armed={armed || undefined} {...rest}>
      <TrashIcon size={iconSize ?? DEFAULT_ICON_SIZE[variant]} />
      {armed ? armedLabel : idleLabel}
    </button>
  )
}
