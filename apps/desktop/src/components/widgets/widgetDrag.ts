import { DEFAULT_WIDGET_SIZE, GRID_GEOMETRY, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { Widget, WidgetSize } from 'shared-types'
import { moveTargetsForWidget } from '../widget-studio/widgetPlacement'

/**
 * Lógica pura do drag do canvas (dnd-kit): ids das células-alvo, validação da
 * âncora de soltura e o retângulo do preview. Sem DOM — testável em unidade.
 */

export type CellAnchor = { column: number; row: number }

export type DropPreviewRect = CellAnchor & { columns: number; rows: number }

const CELL_PREFIX = 'grid-cell:'

export function cellDroppableId(column: number, row: number): string {
  return `${CELL_PREFIX}${column}:${row}`
}

export function parseCellDroppableId(id: string | number | null | undefined): CellAnchor | null {
  if (typeof id !== 'string' || !id.startsWith(CELL_PREFIX)) return null
  const [column, row] = id.slice(CELL_PREFIX.length).split(':').map(Number)
  if (!Number.isInteger(column) || !Number.isInteger(row)) return null
  return { column, row }
}

export function widgetFootprint(widget: Widget, columns: number) {
  const size = (widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small') as WidgetSize
  const dimensions = WIDGET_SIZE_DIMENSIONS[size] ?? { cols: 1, rows: 1 }
  return {
    columns: Math.min(dimensions.cols, columns),
    rows: Math.min(dimensions.rows, GRID_GEOMETRY.ROWS),
  }
}

/** A âncora é um destino válido para o widget? (mesma matemática do backend) */
export function resolveDropAnchor(
  widgets: Widget[],
  widget: Widget,
  anchor: CellAnchor,
  columns: number,
): CellAnchor | null {
  const target = moveTargetsForWidget(widgets, widget, columns)
    .find(candidate => candidate.column === anchor.column && candidate.row === anchor.row)
  return target?.available ? anchor : null
}

/** Retângulo do preview ao soltar na âncora, com clamp nas bordas da grade. */
export function dropPreviewRect(widget: Widget, anchor: CellAnchor, columns: number): DropPreviewRect {
  const footprint = widgetFootprint(widget, columns)
  return {
    column: anchor.column,
    row: anchor.row,
    columns: Math.max(1, Math.min(footprint.columns, columns - anchor.column)),
    rows: Math.max(1, Math.min(footprint.rows, GRID_GEOMETRY.ROWS - anchor.row)),
  }
}

/**
 * Ancora para o widget ficar CENTRALIZADO sobre a célula do ponteiro.
 *
 * Sem isso, pegar o widget pela ponta faz o eixo de movimento acompanhar o
 * ponto de pega — a área de destino não bate com o que se vê sendo arrastado.
 * Com a ancoragem central, o eixo é sempre o meio do widget e o destino
 * destacado coincide com o ghost.
 */
export function centeredAnchor(
  cell: CellAnchor,
  widget: Widget,
  columns: number,
): CellAnchor {
  const footprint = widgetFootprint(widget, columns)
  return {
    column: Math.max(0, Math.min(cell.column - Math.floor(footprint.columns / 2), columns - footprint.columns)),
    row: Math.max(0, Math.min(cell.row - Math.floor(footprint.rows / 2), GRID_GEOMETRY.ROWS - footprint.rows)),
  }
}

/**
 * Âncora efetiva ao soltar sobre uma célula: primeiro a centralizada (o eixo
 * fica no meio do widget); se ela colidir, cai para a própria célula do ponteiro
 * — assim um widget grande ainda encaixa quando encosta na borda ou num vizinho.
 */
export function resolvePointerAnchor(
  widgets: Widget[],
  widget: Widget,
  cell: CellAnchor,
  columns: number,
): CellAnchor | null {
  const centered = centeredAnchor(cell, widget, columns)
  if (resolveDropAnchor(widgets, widget, centered, columns)) return centered
  if (resolveDropAnchor(widgets, widget, cell, columns)) return cell
  return null
}
