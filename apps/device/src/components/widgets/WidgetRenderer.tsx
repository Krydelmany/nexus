import type { Widget, ActionPayload, WidgetSize } from 'shared-types'
import { ButtonWidget } from './ButtonWidget'
import { SliderWidget } from './SliderWidget'
import { TextWidget } from './TextWidget'
import { TimerWidget } from './TimerWidget'
import { StatWidget } from './StatWidget'
import { MediaPlayerWidget } from './MediaPlayerWidget'

// Importa constantes de tamanho do shared-types
const DEFAULT_SIZES: Record<string, WidgetSize> = {
  button: 'small',
  stat: 'small',
  timer: 'small',
  text: 'small',
  slider: 'medium',
  media_player: 'medium',
}

const SIZE_DIMENSIONS: Record<WidgetSize, { cols: number; rows: number }> = {
  small:  { cols: 1, rows: 1 },
  medium: { cols: 2, rows: 1 },
  tall:   { cols: 1, rows: 2 },
  large:  { cols: 2, rows: 2 },
  full:   { cols: 4, rows: 1 },
}

function getWidgetGridStyle(widget: Widget, layoutColumns: number): React.CSSProperties {
  const size = widget.size ?? DEFAULT_SIZES[widget.type] ?? 'small'
  const { cols, rows } = SIZE_DIMENSIONS[size]

  const clampedCols = Math.min(cols, layoutColumns)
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

export function WidgetRenderer({ widget, onAction, layoutColumns = 2 }: { widget: Widget, onAction: (action: ActionPayload) => void, layoutColumns?: number }) {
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
        return <MediaPlayerWidget widget={widget} onAction={onAction} />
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
