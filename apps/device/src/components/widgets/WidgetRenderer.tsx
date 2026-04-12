import type { Widget, ActionPayload, WidgetSize, HtmlWidget as HtmlWidgetType } from 'shared-types'
import { ButtonWidget } from './ButtonWidget'
import { SliderWidget } from './SliderWidget'
import { TextWidget } from './TextWidget'
import { TimerWidget } from './TimerWidget'
import { StatWidget } from './StatWidget'
import { MediaPlayerWidget } from './MediaPlayerWidget'
import { HtmlWidget } from './HtmlWidget'

// Importa constantes de tamanho do shared-types
const DEFAULT_SIZES: Record<string, WidgetSize> = {
  button: 'small',
  stat: 'small',
  timer: 'small',
  text: 'small',
  slider: 'medium',
  media_player: 'medium',
  html: 'medium',
}

const SIZE_DIMENSIONS: Record<WidgetSize, { cols: number; rows: number }> = {
  small:  { cols: 1, rows: 1 },
  medium: { cols: 2, rows: 1 },
  tall:   { cols: 1, rows: 2 },
  large:  { cols: 2, rows: 2 },
  full:   { cols: 4, rows: 1 },
  screen: { cols: 4, rows: 4 },
}

function getEffectiveCols(widget: Widget, layoutColumns: number): number {
  const size = widget.size ?? DEFAULT_SIZES[widget.type] ?? 'small'
  const { cols } = SIZE_DIMENSIONS[size]
  const startCol = widget.gridColumn ?? 0
  // Clamp span para não ultrapassar a borda do grid a partir da coluna inicial
  const maxSpan = layoutColumns - startCol
  return Math.min(cols, maxSpan > 0 ? maxSpan : layoutColumns)
}

function getWidgetGridStyle(widget: Widget, layoutColumns: number): React.CSSProperties {
  const size = widget.size ?? DEFAULT_SIZES[widget.type] ?? 'small'
  const { rows } = SIZE_DIMENSIONS[size]
  const clampedCols = getEffectiveCols(widget, layoutColumns)
  const style: React.CSSProperties = {}

  // Posição explícita via gridColumn/gridRow
  if (widget.gridColumn !== undefined && widget.gridRow !== undefined) {
    style.gridColumn = `${widget.gridColumn + 1} / span ${clampedCols}`
    style.gridRow = `${widget.gridRow + 1} / span ${rows}`
  } else {
    // Fallback: apenas aplica span (posição automática pelo grid)
    if (clampedCols > 1) style.gridColumn = `span ${clampedCols}`
    if (rows > 1) style.gridRow = `span ${rows}`
  }

  return style
}

export function WidgetRenderer({ widget, onAction, layoutColumns = 2, onConfigEdit }: { widget: Widget, onAction: (action: ActionPayload) => void, layoutColumns?: number, onConfigEdit?: (widget: HtmlWidgetType) => void }) {
  const gridStyle = getWidgetGridStyle(widget, layoutColumns)

  const renderWidget = () => {
    switch (widget.type) {
      case 'button':
        return <ButtonWidget widget={widget} onAction={onAction} />
      case 'slider':
        return <SliderWidget widget={widget} onAction={onAction} />
      case 'text':
        return <TextWidget widget={widget} />
      case 'timer':
        return <TimerWidget widget={widget} onAction={onAction} />
      case 'stat':
        return <StatWidget widget={widget} />
      case 'media_player':
        return <MediaPlayerWidget widget={widget} onAction={onAction} effectiveCols={getEffectiveCols(widget, layoutColumns)} layoutColumns={layoutColumns} />
      case 'html':
        return <HtmlWidget widget={widget} effectiveCols={getEffectiveCols(widget, layoutColumns)} layoutColumns={layoutColumns} onConfigEdit={onConfigEdit} />
      default:
        return (
          <div className="h-full rounded-xl p-3 border" style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.04)' }}>
            <span className="text-[11px]" style={{ color: 'var(--text-tertiary)' }}>
              Widget desconhecido: {(widget as { type: string }).type}
            </span>
          </div>
        )
    }
  }

  return (
    <div style={gridStyle} className="h-full">
      {renderWidget()}
    </div>
  )
}
