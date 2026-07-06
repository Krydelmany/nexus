import type { Widget } from 'shared-types'
import { WIDGET_SIZE_DIMENSIONS, DEFAULT_WIDGET_SIZE } from 'shared-types'

export type CellRect = { x: number; y: number; w: number; h: number }

// Deriva a célula (x,y,w,h) ocupada por um widget a partir de gridColumn/gridRow/size —
// o Widget não tem um campo `.position`, essa é a única fonte de verdade real.
export function widgetRect(w: Widget): CellRect {
  const size = w.size ?? DEFAULT_WIDGET_SIZE[w.type]
  const dims = WIDGET_SIZE_DIMENSIONS[size] ?? { cols: 1, rows: 1 }
  return { x: w.gridColumn ?? 0, y: w.gridRow ?? 0, w: dims.cols, h: dims.rows }
}
