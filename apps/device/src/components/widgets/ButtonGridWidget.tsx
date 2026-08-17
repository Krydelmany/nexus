import { useEffect, useRef, useState } from 'react'
import type { ButtonGridWidget as ButtonGridWidgetData, ActionPayload, WidgetSize } from 'shared-types'
import { ButtonCard } from './ButtonCard'
import { SIZE_HEIGHT, calcWidgetWidth } from 'shared-types'
import { buildSkinSrcDoc } from '../../utils/skinUtils'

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
  effectiveCols,
  layoutColumns = 2,
  theme,
}: {
  widget: ButtonGridWidgetData
  onAction: (a: ActionPayload) => void
  effectiveCols?: number
  layoutColumns?: number
  theme?: Record<string, string>
}) {
  if (widget._skin_html) {
    return <DeckSkin widget={widget} effectiveCols={effectiveCols} layoutColumns={layoutColumns} theme={theme} />
  }

  const buttons = widget.buttons ?? []
  // Colunas internas: respeita o que o backend pediu, senão deriva da contagem.
  const columns =
    widget.columns ?? (buttons.length <= 4 ? 2 : buttons.length <= 9 ? 3 : 4)
  const rows = Math.max(1, Math.ceil(buttons.length / columns))
  const density = rows >= 4 ? 'dense' : rows === 3 ? 'compact' : 'comfortable'
  const gap = rows >= 4 ? 4 : rows === 3 ? 6 : 10

  return (
    <div
      style={{
        width: '100%',
        height: '100%',
        display: 'grid',
        gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
        gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))`,
        // Gap interno menor: na célula 'large' de 210px, 2 linhas de cards ~100px
        gap,
      }}
      data-density={density}
    >
      {buttons.map((b, i) => (
        <ButtonCard
          key={i}
          icon={b.icon}
          label={b.label}
          sublabel={b.sublabel}
          accent={b.accent}
          density={density}
          onPress={() => onAction(b.action)}
        />
      ))}
    </div>
  )
}

// ---------------------------------------------------------------------------
// DeckSkin — renderiza iframe de tema visual com os botões reais do deck.
// Diferente de MediaSkin/SystemMonitorSkin: os dados não mudam a cada tick —
// só quando o deck é editado (botão adicionado/removido) — então o postMessage
// é reenviado por mudança de conteúdo (widget.buttons), não por polling.
// ---------------------------------------------------------------------------

function DeckSkin({ widget, effectiveCols, layoutColumns = 2, theme }: {
  widget: ButtonGridWidgetData
  effectiveCols?: number
  layoutColumns?: number
  theme?: Record<string, string>
}) {
  const size = (widget.size ?? 'large') as WidgetSize
  const h = SIZE_HEIGHT[size]
  const colSpan = effectiveCols ?? 2
  const w = calcWidgetWidth(colSpan, layoutColumns)

  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [ready, setReady] = useState(false)
  const buttons = widget.buttons ?? []
  const buttonsKey = JSON.stringify(buttons)

  const sendButtons = () => {
    iframeRef.current?.contentWindow?.postMessage({
      type: 'nexus_buttons',
      data: {
        buttons: buttons.map(b => ({
          label: b.label,
          icon: b.icon,
          sublabel: b.sublabel,
          accent: b.accent,
          command: b.action.command,
          args: b.action.args ?? {},
        })),
      },
    }, '*')
  }

  useEffect(() => {
    if (ready) sendButtons()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, buttonsKey])

  return (
    <div style={{ width: '100%', height: h, borderRadius: 12, overflow: 'hidden', flexShrink: 0 }}>
      <iframe
        ref={iframeRef}
        srcDoc={buildSkinSrcDoc(widget._skin_html!, w, h, theme)}
        onLoad={() => { setReady(true); sendButtons() }}
        sandbox="allow-scripts"
        width={w}
        height={h}
        style={{ border: 'none', display: 'block' }}
        title={widget.label ?? 'Deck Skin'}
      />
    </div>
  )
}
