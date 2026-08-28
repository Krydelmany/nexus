import {
  DEFAULT_WIDGET_SIZE,
  GRID_GEOMETRY,
  WIDGET_SIZE_DIMENSIONS,
} from 'shared-types'
import type { Widget, WidgetSize } from 'shared-types'

type GridPosition = { column: number; row: number }

function widgetSize(widget: Widget): WidgetSize {
  return (widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small') as WidgetSize
}

function footprint(widget: Widget, columns: number) {
  const dimensions = WIDGET_SIZE_DIMENSIONS[widgetSize(widget)] ?? { cols: 1, rows: 1 }
  return {
    columns: Math.min(dimensions.cols, columns),
    rows: Math.min(dimensions.rows, GRID_GEOMETRY.ROWS),
  }
}

function overlaps(
  first: GridPosition & { columns: number; rows: number },
  second: GridPosition & { columns: number; rows: number },
) {
  return first.column < second.column + second.columns
    && first.column + first.columns > second.column
    && first.row < second.row + second.rows
    && first.row + first.rows > second.row
}

export function canMoveWidgetTo(
  widgets: Widget[],
  widget: Widget,
  columns: number,
  column: number,
  row: number,
): boolean {
  const targetSize = footprint(widget, columns)
  if (
    column < 0
    || row < 0
    || column + targetSize.columns > columns
    || row + targetSize.rows > GRID_GEOMETRY.ROWS
  ) return false

  const target = { column, row, ...targetSize }
  return !widgets.some(other => {
    if (other.id === widget.id) return false
    if (typeof other.gridColumn !== 'number' || typeof other.gridRow !== 'number') return false
    const otherSize = footprint(other, columns)
    return overlaps(target, {
      column: other.gridColumn,
      row: other.gridRow,
      ...otherSize,
    })
  })
}

export function moveTargetsForWidget(widgets: Widget[], widget: Widget, columns: number) {
  const targets: Array<GridPosition & { available: boolean }> = []
  for (let row = 0; row < GRID_GEOMETRY.ROWS; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      targets.push({
        column,
        row,
        available: (
          (widget.gridColumn !== column || widget.gridRow !== row)
          && canMoveWidgetTo(widgets, widget, columns, column, row)
        ),
      })
    }
  }
  return targets
}
