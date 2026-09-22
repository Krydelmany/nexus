import { useEffect, useRef, useState } from 'react'
import type { ButtonGridWidget as ButtonGridWidgetData, ActionPayload, WidgetSize } from 'shared-types'
import { ButtonCard } from './ButtonCard'
import { WidgetEmpty } from './InstrumentParts'
import { getWidgetForm } from './widgetForm'
import { SIZE_HEIGHT, calcWidgetWidth } from 'shared-types'
import { buildSkinSrcDoc } from '../../utils/skinUtils'

/**
 * ButtonGridWidget — deck estilo Stream Deck de botões NATIVOS funcionais.
 *
 * Substitui os "decks" que a IA pintava em HTML (bonitos mas mortos): cada botão
 * dispara um comando REAL via onAction → button_press → plugin.execute. Os comandos
 * são validados contra o command registry no backend (plugin controls), então aqui
 * só renderizamos e encaminhamos.
 *
 * Responsivo: sem `columns` explícito, a grade interna é derivada para células o
 * mais próximas de quadradas possível na forma física do card (1×2, 2×2, 3×2,
 * 1×3...), punindo células vazias. Em cards muito baixos/largos isso evita botões
 * altos e espremidos.
 */

// Escolhe o nº de colunas internas que deixa as células mais quadradas possível.
function deriveColumns(count: number, width: number, height: number): number {
  if (count <= 1) return 1
  let best = 1
  let bestScore = Number.POSITIVE_INFINITY
  const maxCols = Math.min(4, count)
  for (let cols = 1; cols <= maxCols; cols++) {
    const rows = Math.ceil(count / cols)
    const cellW = width / cols
    const cellH = height / rows
    if (cellW <= 0 || cellH <= 0) continue
    const aspectError = Math.abs(Math.log(cellW / cellH))
    const waste = (cols * rows - count) * 0.25
    const score = aspectError + waste
    if (score < bestScore) {
      bestScore = score
      best = cols
    }
  }
  return best
}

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

  const form = getWidgetForm(widget, effectiveCols, layoutColumns)
  const buttons = widget.buttons ?? []

  if (buttons.length === 0) {
    return (
      <div
        className="widget-card h-full"
        style={{ background: 'var(--surface-1)', border: '1px solid rgba(255,255,255,0.07)', display: 'flex', padding: 10 }}
      >
        <WidgetEmpty
          title="Deck vazio"
          hint="Adicione comandos a este deck no app"
          compact={form.single}
        />
      </div>
    )
  }

  // Colunas internas: respeita o que o backend pediu, senão deriva da forma física.
  const columns = widget.columns ?? deriveColumns(buttons.length, form.width, form.height)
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
      data-deck-columns={columns}
    >
      {buttons.map((b, i) => (
        <ButtonCard
          key={i}
          icon={b.icon}
          iconB64={b.icon_b64}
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
          icon_b64: b.icon_b64,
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
    <div style={{ width: '100%', height: h, borderRadius: 26, overflow: 'hidden', flexShrink: 0 }}>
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
