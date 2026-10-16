import { GRID_GEOMETRY, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { WidgetSize } from 'shared-types'
import { WIDGET_SIZE_LABELS, formatWidgetSize } from './widgetCatalog'
import type { SizePlans } from './useSizePlans'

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
  /** Simulação do Core por tamanho: o que não cabe fica indisponível, com o motivo no title. */
  plans?: SizePlans
  /** Mostra no palco o painel com aquele tamanho (null = parar). */
  onPreview?: (size: WidgetSize | null) => void
}

/**
 * Picker de tamanho em forma de pegada (footprint).
 *
 * A grade 4×4 é a mesma do device: cada botão desenha o espaço que o widget
 * ocupa, então a escolha é espacial — não uma lista de nomes. O rótulo pt-BR
 * fica abaixo e a medida (2×2) no title/livrado. Passar o mouse ou focar um
 * tamanho mostra no palco como o painel ficaria.
 */
export function SizeFootprintPicker({
  sizes,
  selected,
  defaultSize,
  onSelect,
  disabled = false,
  label,
  compact = false,
  plans = {},
  onPreview,
}: SizeFootprintPickerProps) {
  return (
    <div className="studio-footprints" data-compact={compact || undefined} role="group" aria-label={label}>
      {sizes.map(size => {
        const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
        const active = size === selected
        const plan = plans[size]
        const blocked = plan?.status === 'blocked' && !active
        return (
          <button
            key={size}
            type="button"
            className="studio-footprint"
            aria-pressed={active}
            data-blocked={blocked || undefined}
            disabled={disabled || blocked}
            title={blocked && plan?.status === 'blocked' ? `${formatWidgetSize(size)} — ${plan.message}` : formatWidgetSize(size)}
            onClick={() => onSelect(size)}
            onMouseEnter={() => onPreview?.(size)}
            onMouseLeave={() => onPreview?.(null)}
            onFocus={() => onPreview?.(size)}
            onBlur={() => onPreview?.(null)}
          >
            <span className="studio-footprint__grid" aria-hidden="true">
              {Array.from({ length: GRID_COLS * GRID_ROWS }, (_, index) => (
                <i key={index} data-filled={index < cols * rows} />
              ))}
            </span>
            <span className="studio-footprint__label">
              {WIDGET_SIZE_LABELS[size]}
              {size === defaultSize && <em> · padrão</em>}
              {blocked && <em> · não cabe</em>}
            </span>
          </button>
        )
      })}
    </div>
  )
}
