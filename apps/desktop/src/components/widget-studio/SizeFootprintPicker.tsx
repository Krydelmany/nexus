import { GRID_GEOMETRY, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { WidgetSize } from 'shared-types'
import { WIDGET_SIZE_LABELS, formatWidgetSize } from './widgetCatalog'

/** A grade do device é 4×4 — é ela que o footprint desenha. */
const GRID_COLS = 4
const GRID_ROWS = GRID_GEOMETRY.ROWS

export interface SizeFootprintPickerProps {
  sizes: WidgetSize[]
  selected: WidgetSize
  defaultSize?: WidgetSize
  onSelect: (size: WidgetSize) => void
  disabled?: boolean
  /** Rótulo do grupo (nome do widget) para leitores de tela. */
  label: string
  compact?: boolean
}

/**
 * Picker de tamanho em forma de pegada (footprint).
 *
 * A grade 4×4 é a mesma do device: cada botão desenha o espaço que o widget
 * ocupa, então a escolha é espacial — não uma lista de nomes. O rótulo pt-BR
 * fica abaixo e a medida (2×2) no title/livrado.
 */
export function SizeFootprintPicker({
  sizes,
  selected,
  defaultSize,
  onSelect,
  disabled = false,
  label,
  compact = false,
}: SizeFootprintPickerProps) {
  return (
    <div className="studio-footprints" data-compact={compact || undefined} role="group" aria-label={label}>
      {sizes.map(size => {
        const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
        const active = size === selected
        return (
          <button
            key={size}
            type="button"
            className="studio-footprint"
            aria-pressed={active}
            disabled={disabled}
            title={formatWidgetSize(size)}
            onClick={() => onSelect(size)}
          >
            <span className="studio-footprint__grid" aria-hidden="true">
              {Array.from({ length: GRID_COLS * GRID_ROWS }, (_, index) => (
                <i key={index} data-filled={index < cols * rows} />
              ))}
            </span>
            <span className="studio-footprint__label">
              {WIDGET_SIZE_LABELS[size]}
              {size === defaultSize && <em> · padrão</em>}
            </span>
          </button>
        )
      })}
    </div>
  )
}
