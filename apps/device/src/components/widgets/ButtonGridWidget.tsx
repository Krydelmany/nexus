import type { ButtonGridWidget as ButtonGridWidgetData, ActionPayload } from 'shared-types'
import { ButtonCard } from './ButtonCard'

/**
 * ButtonGridWidget — deck estilo Stream Deck de botões NATIVOS funcionais.
 *
 * Substitui os "decks" que a IA pintava em HTML (bonitos mas mortos): cada botão
 * dispara um comando REAL via onAction → button_press → plugin.execute. Os comandos
 * são validados contra o command registry no backend (plugin controls), então aqui
 * só renderizamos e encaminhamos.
 */
export function ButtonGridWidget({
  widget,
  onAction,
}: {
  widget: ButtonGridWidgetData
  onAction: (a: ActionPayload) => void
}) {
  const buttons = widget.buttons ?? []
  // Colunas internas: respeita o que o backend pediu, senão deriva da contagem.
  const columns =
    widget.columns ?? (buttons.length <= 4 ? 2 : buttons.length <= 9 ? 3 : 4)

  return (
    <div
      style={{
        width: '100%',
        height: '100%',
        display: 'grid',
        gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
        gridAutoRows: 'minmax(0, 1fr)',
        gap: 10,
      }}
    >
      {buttons.map((b, i) => (
        <ButtonCard
          key={i}
          icon={b.icon}
          label={b.label}
          sublabel={b.sublabel}
          accent={b.accent}
          onPress={() => onAction(b.action)}
        />
      ))}
    </div>
  )
}
