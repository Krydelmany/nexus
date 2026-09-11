import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { HtmlWidget, Widget, WidgetSize } from 'shared-types'
import {
  GRID_GEOMETRY,
  SIZE_HEIGHT,
  WIDGET_SIZE_DIMENSIONS,
  DEFAULT_WIDGET_SIZE,
  calcWidgetWidth,
} from 'shared-types'
import { DeviceWidget } from './DeviceWidget'
import { DEVICE_CSS_VARS_STYLE } from '../../utils/deviceTokens'
import { moveTargetsForWidget } from '../widget-studio/widgetPlacement'

/**
 * Miniaturas fiéis do device — os espelhos (DeviceWidget) são renderizados nos
 * PX REAIS do palco 800×480 (células de 100/210px, fontes 1:1 com o device) e
 * reduzidos por transform: scale. Mesmo padrão de miniatura do SkinsGallery e
 * do HtmlWidgetPreview (ResizeObserver + scale), agora para o palco inteiro.
 *
 * - `DeviceMiniature`: o palco completo (RightPanel) — grid idêntico ao
 *   DeviceScreen do device (padding/gap 10, 4 linhas fixas, sem scroll).
 * - `WidgetMiniature`: um widget solto (galeria) — dimensões reais do tamanho
 *   escolhido, escalado para caber no box do card. O palco recebe a escala do
 *   perfil ativo; a galeria permanece em 1× para comparação consistente.
 */

// Palco sem a status bar (30px) — em miniatura ela é só ruído.
const STAGE_W = GRID_GEOMETRY.STAGE_WIDTH
const STAGE_H = GRID_GEOMETRY.STAGE_HEIGHT - GRID_GEOMETRY.STATUS_BAR_HEIGHT

// mode 'width': escala pela largura (palco inteiro — a altura acompanha);
// mode 'contain': cabe nas duas dimensões sem passar de 1 (widget solto num box).
function useFitScale(baseW: number, baseH: number, mode: 'width' | 'contain') {
  const ref = useRef<HTMLDivElement>(null)
  const [scale, setScale] = useState(0)

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const measure = () => {
      const { clientWidth: cw, clientHeight: ch } = el
      if (cw <= 0) return
      setScale(mode === 'width'
        ? cw / baseW
        : Math.min(1, cw / baseW, ch > 0 ? ch / baseH : 1))
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [baseW, baseH, mode])

  return { ref, scale }
}

// Espelha o posicionamento do WidgetRenderer do device: posição explícita
// (gridColumn/gridRow base-0 → base-1 + span com clamp) ou fallback span-only.
function gridPlacement(widget: Widget, layoutCols: number): React.CSSProperties {
  const size = (widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small') as WidgetSize
  const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size] ?? { cols: 1, rows: 1 }
  const style: React.CSSProperties = {}
  if (typeof widget.gridColumn === 'number' && typeof widget.gridRow === 'number') {
    const col = Math.max(0, Math.min(widget.gridColumn, layoutCols - 1))
    const span = Math.max(1, Math.min(cols, layoutCols - col))
    style.gridColumn = `${col + 1} / span ${span}`
    style.gridRow = `${widget.gridRow + 1} / span ${rows}`
  } else {
    if (cols > 1) style.gridColumn = `span ${Math.min(cols, layoutCols)}`
    if (rows > 1) style.gridRow = `span ${rows}`
  }
  return style
}

export interface DeviceMiniatureGridProps {
  widgets: Widget[]
  columns: number
  uiScale: number
  selectedWidgetId?: string | null
  confirmedWidgetId?: string | null
  onSelectWidget?: (widget: Widget) => void
  onEditConfig?: (widget: HtmlWidget) => void
}

function selectionLabel(widget: Widget): string {
  const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small'
  return `Selecionar ${widget.label ?? widget.type}, ${widget.type}, tamanho ${size}`
}

export function DeviceMiniatureGrid({
  widgets,
  columns,
  uiScale,
  selectedWidgetId,
  confirmedWidgetId,
  onSelectWidget,
  onEditConfig,
}: DeviceMiniatureGridProps) {
  return widgets.map(widget => {
    const selectable = Boolean(onSelectWidget)
    const selected = widget.id === selectedWidgetId

    return (
      <div
        key={widget.id}
        className="device-miniature__cell"
        data-widget-id={widget.id}
        data-selected={selected}
        data-confirmed={widget.id === confirmedWidgetId}
        style={{ ...gridPlacement(widget, columns), minWidth: 0, minHeight: 0 }}
      >
        <DeviceWidget
          widget={widget}
          currentColumns={columns}
          uiScale={uiScale}
          onEditConfig={onEditConfig}
        />
        {selectable && (
          <button
            type="button"
            className="device-miniature__select-target"
            aria-label={selectionLabel(widget)}
            aria-pressed={selected}
            onClick={() => onSelectWidget?.(widget)}
          />
        )}
      </div>
    )
  })
}

export function DeviceMiniature({
  widgets,
  columns,
  uiScale = 1,
  selectedWidgetId,
  confirmedWidgetId,
  onSelectWidget,
  onEditConfig,
  movingWidgetId,
  movePending = false,
  onMoveWidget,
}: {
  widgets: Widget[]
  columns: number
  uiScale?: number
  selectedWidgetId?: string | null
  confirmedWidgetId?: string | null
  onSelectWidget?: (widget: Widget) => void
  onEditConfig?: (widget: HtmlWidget) => void
  movingWidgetId?: string | null
  movePending?: boolean
  onMoveWidget?: (column: number, row: number) => void
}) {
  const { ref, scale } = useFitScale(STAGE_W, STAGE_H, 'width')
  const cols = Math.max(2, columns)
  const movingWidget = movingWidgetId
    ? widgets.find(widget => widget.id === movingWidgetId) ?? null
    : null
  const moveTargets = movingWidget ? moveTargetsForWidget(widgets, movingWidget, cols) : []

  useEffect(() => {
    if (!movingWidget) return
    const frame = requestAnimationFrame(() => ref.current?.focus())
    return () => cancelAnimationFrame(frame)
  }, [movingWidget, ref])

  const handleMoveKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (!movingWidget || !onMoveWidget || movePending) return
    const directions: Record<string, [number, number]> = {
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
    }
    const direction = directions[event.key]
    if (!direction) return
    event.preventDefault()
    const column = (movingWidget.gridColumn ?? 0) + direction[0]
    const row = (movingWidget.gridRow ?? 0) + direction[1]
    if (moveTargets.some(target => target.available && target.column === column && target.row === row)) {
      onMoveWidget(column, row)
    }
  }

  return (
    <div
      ref={ref}
      className="device-miniature"
      tabIndex={movingWidget ? 0 : undefined}
      onKeyDown={handleMoveKeyDown}
      aria-label={movingWidget ? `Escolha um novo espaço para ${movingWidget.label ?? movingWidget.type}. Use as setas ou selecione uma célula livre.` : undefined}
      style={{
        width: '100%',
        height: Math.round(STAGE_H * scale),
      }}
    >
      {scale > 0 && (
        <div
          className="device-miniature__scale-layer"
          style={{
            ...DEVICE_CSS_VARS_STYLE,
            width: STAGE_W,
            height: STAGE_H,
            transform: `scale(${scale})`,
            transformOrigin: 'top left',
            display: 'grid',
            gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
            gridTemplateRows: `repeat(${GRID_GEOMETRY.ROWS}, minmax(0, 1fr))`,
            gap: GRID_GEOMETRY.GAP,
            padding: GRID_GEOMETRY.PADDING,
            position: 'relative',
          }}
        >
          <DeviceMiniatureGrid
            widgets={widgets}
            columns={cols}
            uiScale={uiScale}
            selectedWidgetId={selectedWidgetId}
            confirmedWidgetId={confirmedWidgetId}
            onSelectWidget={onSelectWidget}
            onEditConfig={onEditConfig}
          />
          {movingWidget && onMoveWidget && (
            <div
              className="device-miniature__move-targets"
              aria-label="Espaços disponíveis para mover o widget"
              style={{
                gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
                gridTemplateRows: `repeat(${GRID_GEOMETRY.ROWS}, minmax(0, 1fr))`,
                gap: GRID_GEOMETRY.GAP,
                padding: GRID_GEOMETRY.PADDING,
              }}
            >
              {moveTargets.map(target => (
                <button
                  key={`${target.column}-${target.row}`}
                  type="button"
                  className="device-miniature__move-target"
                  data-available={target.available}
                  disabled={!target.available || movePending}
                  style={{ gridColumn: target.column + 1, gridRow: target.row + 1 }}
                  aria-label={target.available
                    ? `Mover para coluna ${target.column + 1}, linha ${target.row + 1}`
                    : `Coluna ${target.column + 1}, linha ${target.row + 1} indisponível`}
                  onClick={() => onMoveWidget(target.column, target.row)}
                />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function WidgetMiniature({ widget, size, columns = 2 }: {
  widget: Widget
  size?: WidgetSize
  columns?: number
}) {
  const effSize = (size ?? widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small') as WidgetSize
  const { cols } = WIDGET_SIZE_DIMENSIONS[effSize] ?? { cols: 1 }
  const span = Math.max(1, Math.min(cols, columns))
  const w = calcWidgetWidth(span, columns)
  const h = SIZE_HEIGHT[effSize] ?? GRID_GEOMETRY.ROW_HEIGHT

  const { ref, scale } = useFitScale(w, h, 'contain')

  // O size escolhido desce ao espelho — variantes de layout (timer/sysmon) reagem.
  const previewWidget = { ...widget, size: effSize } as Widget

  return (
    <div
      ref={ref}
      style={{
        width: '100%',
        height: '100%',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        overflow: 'hidden',
      }}
    >
      {scale > 0 && (
        <div
          style={{
            ...DEVICE_CSS_VARS_STYLE,
            width: w,
            height: h,
            flexShrink: 0,
            transform: `scale(${scale})`,
            transformOrigin: 'center',
          }}
        >
          <DeviceWidget widget={previewWidget} currentColumns={columns} />
        </div>
      )}
    </div>
  )
}
