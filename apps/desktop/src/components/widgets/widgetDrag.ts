import { DEFAULT_WIDGET_SIZE, GRID_GEOMETRY, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { Widget, WidgetSize } from 'shared-types'
import { moveTargetsForWidget } from '../widget-studio/widgetPlacement'

/**
 * Lógica pura do drag do canvas: validação da âncora de soltura, retângulo do
 * preview e conversão de coordenadas do ponteiro para célula. Sem DOM.
 */

export type CellAnchor = { column: number; row: number }

export type DropPreviewRect = CellAnchor & { columns: number; rows: number }

export type Point = { x: number; y: number }

export type GridRect = { left: number; top: number; width: number; height: number }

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
 */
export function centeredAnchor(cell: CellAnchor, widget: Widget, columns: number): CellAnchor {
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

/**
 * Célula da grade sob um ponto da tela (px de viewport).
 *
 * O `over` do dnd-kit não é confiável quando o palco é escalado por transform —
 * o ponteiro é convertido para o espaço da grade pela geometria real do palco.
 * Retorna null fora da grade.
 */
export function anchorFromPoint(point: Point, gridRect: GridRect, columns: number): CellAnchor | null {
  // Altura da grade (fora a régua de status, se houver): 4×100 + 3×10 + 2×10.
  const gridHeight = GRID_GEOMETRY.GRID_HEIGHT + GRID_GEOMETRY.PADDING * 2
  const scaleX = gridRect.width / GRID_GEOMETRY.STAGE_WIDTH
  const scaleY = gridRect.height / gridHeight
  if (!scaleX || !scaleY) return null

  const localX = (point.x - gridRect.left) / scaleX
  const localY = (point.y - gridRect.top) / scaleY
  const colWidth = (GRID_GEOMETRY.TOTAL_WIDTH - (columns - 1) * GRID_GEOMETRY.GAP) / columns
  const column = Math.floor((localX - GRID_GEOMETRY.PADDING) / (colWidth + GRID_GEOMETRY.GAP))
  const row = Math.floor((localY - GRID_GEOMETRY.PADDING) / (GRID_GEOMETRY.ROW_HEIGHT + GRID_GEOMETRY.GAP))

  if (column < 0 || row < 0 || column >= columns || row >= GRID_GEOMETRY.ROWS) return null
  return { column, row }
}

/** Ponto do ponteiro = coordenada do evento de ativação + delta do dnd-kit. */
export function pointerFromDrag(
  activatorEvent: Event | null | undefined,
  delta: { x: number; y: number },
): Point | null {
  if (!activatorEvent || !('clientX' in activatorEvent)) return null
  const event = activatorEvent as PointerEvent
  return { x: event.clientX + delta.x, y: event.clientY + delta.y }
}
