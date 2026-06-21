import type { ActionPayload, ButtonWidget as ButtonWidgetData } from 'shared-types'
import { ButtonCard } from './ButtonCard'

/**
 * ButtonWidget — botão único. Apenas envolve o ButtonCard compartilhado
 * (mesma estética usada no deck/button_grid) e liga o clique à ação real.
 */
export function ButtonWidget({ widget, onAction }: { widget: ButtonWidgetData, onAction: (a: ActionPayload) => void }) {
  return (
    <ButtonCard
      icon={widget.icon}
      label={widget.label ?? ''}
      onPress={() => onAction(widget.action)}
    />
  )
}
