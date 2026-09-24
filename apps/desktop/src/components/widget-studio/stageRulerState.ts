import { DEFAULT_WIDGET_SIZE, GRID_GEOMETRY, WIDGET_SIZE_DIMENSIONS, getEffectiveWidgetCols } from 'shared-types'
import type { Widget } from 'shared-types'

export interface WidgetSpan {
  column: number
  row: number
  columns: number
  rows: number
}

/** Espaço ocupado pelo widget na grade (base 0), com o clamp de colunas. */
export function widgetSpan(widget: Widget, columns: number): WidgetSpan {
  const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small'
  const rows = WIDGET_SIZE_DIMENSIONS[size]?.rows ?? 1
  const cols = getEffectiveWidgetCols(widget, columns)
  return {
    column: widget.gridColumn ?? 0,
    row: widget.gridRow ?? 0,
    columns: cols,
    rows,
  }
}

/** Cota legível: `C1–2 · L1–1 · 2×1`. */
export function formatWidgetSpan(span: WidgetSpan): string {
  return `C${span.column + 1}–${span.column + span.columns} · L${span.row + 1}–${span.row + span.rows} · ${span.columns}×${span.rows}`
}

/** Centro de cada coluna, em px do palco 800×480 (a régua usa em %). */
export function columnCenter(index: number, columns: number): number {
  const colWidth = (GRID_GEOMETRY.TOTAL_WIDTH - (columns - 1) * GRID_GEOMETRY.GAP) / columns
  return GRID_GEOMETRY.PADDING + index * (colWidth + GRID_GEOMETRY.GAP) + colWidth / 2
}

/** Centro de cada linha, em px do palco 800×480 (a régua usa em %). */
export function rowCenter(index: number): number {
  return (
    GRID_GEOMETRY.STATUS_BAR_HEIGHT
    + GRID_GEOMETRY.PADDING
    + index * (GRID_GEOMETRY.ROW_HEIGHT + GRID_GEOMETRY.GAP)
    + GRID_GEOMETRY.ROW_HEIGHT / 2
  )
}
