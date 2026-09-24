import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'
import {
  DndContext,
  DragOverlay,
  MeasuringStrategy,
  PointerSensor,
  pointerWithin,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
  type Modifier,
} from '@dnd-kit/core'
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
import { WIDGET_SIZE_LABELS, WIDGET_TYPE_LABELS } from '../widget-studio/widgetCatalog'
import {
  cellDroppableId,
  dropPreviewRect,
  parseCellDroppableId,
  resolveDropAnchor,
  resolvePointerAnchor,
  widgetFootprint,
  type CellAnchor,
} from './widgetDrag'

/**
 * Coloca o CENTRO do widget sob o ponteiro, ignorando onde o usuário agarrou.
 * Sem isso, pegar pela ponta desloca o eixo do movimento e a área de destino
 * deixa de bater com o ghost. Só o eixo muda; o resto do arrasto é do dnd-kit.
 */
const centerOnPointer: Modifier = ({ transform, activeNodeRect, activatorEvent }) => {
  if (!activeNodeRect || !('clientX' in activatorEvent)) return transform
  const pointerX = (activatorEvent as PointerEvent).clientX
  const pointerY = (activatorEvent as PointerEvent).clientY
  const centerX = activeNodeRect.left + activeNodeRect.width / 2
  const centerY = activeNodeRect.top + activeNodeRect.height / 2
  return {
    ...transform,
    x: transform.x + (pointerX - centerX),
    y: transform.y + (pointerY - centerY),
  }
}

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
  /** Recebe o ID do widget (não o objeto) — o estado do estúdio guarda ids. */
  onSelectWidget?: (widgetId: string) => void
  onEditConfig?: (widget: HtmlWidget) => void
  dragEnabled?: boolean
}

type WidgetCellProps = {
  widget: Widget
  columns: number
  uiScale: number
  selected: boolean
  confirmed: boolean
  /** Recebe o ID do widget (não o objeto) — o estado do estúdio guarda ids. */
  onSelectWidget?: (widgetId: string) => void
  onEditConfig?: (widget: HtmlWidget) => void
}

function selectionLabel(widget: Widget): string {
  const size = (widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small') as WidgetSize
  const typeLabel = WIDGET_TYPE_LABELS[widget.type] ?? widget.type
  return `Selecionar ${widget.label ?? typeLabel}, tamanho ${WIDGET_SIZE_LABELS[size] ?? size}`
}

function WidgetCellContent({ widget, columns, uiScale, selected, onSelectWidget, onEditConfig }: WidgetCellProps) {
  return (
    <>
      <DeviceWidget
        widget={widget}
        currentColumns={columns}
        uiScale={uiScale}
        onEditConfig={onEditConfig}
      />
      {onSelectWidget && (
        <button
          type="button"
          className="device-miniature__select-target"
          aria-label={selectionLabel(widget)}
          aria-pressed={selected}
          onClick={() => onSelectWidget(widget.id)}
        />
      )}
    </>
  )
}

function PlainWidgetCell(props: WidgetCellProps) {
  const { widget, columns, selected, confirmed } = props
  return (
    <div
      className="device-miniature__cell"
      data-widget-id={widget.id}
      data-selected={selected}
      data-confirmed={confirmed}
      style={{ ...gridPlacement(widget, columns), minWidth: 0, minHeight: 0 }}
    >
      <WidgetCellContent {...props} />
    </div>
  )
}

// Célula arrastável: o listener fica no wrapper (o clique curto continua
// selecionando pelo botão interno; o arrasto só começa após 6px). O
// onDragStart previne o drag nativo do navegador (imagem/texto) que cancelaria
// o gesto do dnd-kit.
function DraggableWidgetCell(props: WidgetCellProps) {
  const { widget, columns, selected, confirmed } = props
  const { listeners, setNodeRef, isDragging } = useDraggable({ id: widget.id })

  return (
    <div
      ref={setNodeRef}
      {...listeners}
      onDragStart={event => event.preventDefault()}
      className="device-miniature__cell"
      data-widget-id={widget.id}
      data-selected={selected}
      data-confirmed={confirmed}
      data-draggable="true"
      data-dragging={isDragging}
      style={{ ...gridPlacement(widget, columns), minWidth: 0, minHeight: 0, touchAction: 'none' }}
    >
      <WidgetCellContent {...props} />
    </div>
  )
}

export function DeviceMiniatureGrid({
  widgets,
  columns,
  uiScale,
  selectedWidgetId,
  confirmedWidgetId,
  onSelectWidget,
  onEditConfig,
  dragEnabled = false,
}: DeviceMiniatureGridProps) {
  return widgets.map(widget => {
    const cellProps: WidgetCellProps = {
      widget,
      columns,
      uiScale,
      selected: widget.id === selectedWidgetId,
      confirmed: widget.id === confirmedWidgetId,
      onSelectWidget,
      onEditConfig,
    }
    return dragEnabled
      ? <DraggableWidgetCell key={widget.id} {...cellProps} />
      : <PlainWidgetCell key={widget.id} {...cellProps} />
  })
}

function DropCell({ column, row }: CellAnchor) {
  const { setNodeRef } = useDroppable({ id: cellDroppableId(column, row) })
  return (
    <div
      ref={setNodeRef}
      className="device-miniature__move-target device-miniature__move-target--drag"
      style={{ gridColumn: column + 1, gridRow: row + 1 }}
      aria-hidden="true"
    />
  )
}

// Um único retângulo cobrindo o footprint inteiro — lê melhor do que células
// soltas piscando, e mostra exatamente onde o widget vai encaixar.
function DropPreview({ widget, anchor, columns }: { widget: Widget; anchor: CellAnchor; columns: number }) {
  const rect = dropPreviewRect(widget, anchor, columns)
  return (
    <div
      className="device-miniature__drop-preview"
      style={{
        gridColumn: `${rect.column + 1} / span ${rect.columns}`,
        gridRow: `${rect.row + 1} / span ${rect.rows}`,
      }}
      aria-hidden="true"
    />
  )
}

export function DeviceMiniature({
  widgets,
  columns,
  uiScale = 1,
  selectedWidgetId,
  confirmedWidgetId,
  onSelectWidget,
  onEditConfig,
  onMoveWidget,
  header,
}: {
  widgets: Widget[]
  columns: number
  uiScale?: number
  selectedWidgetId?: string | null
  confirmedWidgetId?: string | null
  onSelectWidget?: (widgetId: string) => void
  onEditConfig?: (widget: HtmlWidget) => void
  onMoveWidget?: (widgetId: string, column: number, row: number) => void
  /** Régua de status do device (espelho fiel dos 30px reais). */
  header?: ReactNode
}) {
  // Com cabeçalho o palco tem a altura real (800×480); sem ele, só a grade.
  const stageHeight = header ? GRID_GEOMETRY.STAGE_HEIGHT : STAGE_H
  const { ref, scale } = useFitScale(STAGE_W, stageHeight, 'width')
  const cols = Math.max(2, columns)

  // Drag direto no canvas (dnd-kit): o alvo é a célula 1×1 sob o ponteiro e a
  // disponibilidade usa a mesma matemática do backend (widgetPlacement).
  const dragEnabled = Boolean(onMoveWidget)
  const [draggingId, setDraggingId] = useState<string | null>(null)
  const [previewAnchor, setPreviewAnchor] = useState<CellAnchor | null>(null)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }))

  const draggingWidget = draggingId
    ? widgets.find(widget => widget.id === draggingId) ?? null
    : null

  const handleDragStart = (event: DragStartEvent) => {
    setDraggingId(String(event.active.id))
    setPreviewAnchor(null)
  }

  const handleDragOver = (event: DragOverEvent) => {
    const cell = parseCellDroppableId(event.over?.id)
    const widget = widgets.find(candidate => candidate.id === String(event.active.id)) ?? null
    if (!widget) {
      setPreviewAnchor(null)
      return
    }
    // Fora da grade (gap/borda) mantém o último alvo válido — soltar ali ainda
    // encaixa; sobre uma célula, o destino é centralizado no ponteiro.
    if (!cell) return
    setPreviewAnchor(resolvePointerAnchor(widgets, widget, cell, cols))
  }

  const handleDragEnd = (event: DragEndEvent) => {
    const cell = parseCellDroppableId(event.over?.id)
    const widget = widgets.find(candidate => candidate.id === String(event.active.id)) ?? null
    const anchor = cell && widget
      ? resolvePointerAnchor(widgets, widget, cell, cols) ?? previewAnchor
      : previewAnchor
    setDraggingId(null)
    setPreviewAnchor(null)
    if (!anchor || !widget || !onMoveWidget) return
    if (resolveDropAnchor(widgets, widget, anchor, cols)) {
      onMoveWidget(widget.id, anchor.column, anchor.row)
    }
  }

  const handleDragCancel = () => {
    setDraggingId(null)
    setPreviewAnchor(null)
  }

  // Anúncios em pt-BR para leitores de tela durante o arrasto.
  const announcements = useMemo(() => ({
    onDragStart: ({ active }: DragStartEvent) => {
      const widget = widgets.find(candidate => candidate.id === String(active.id))
      return `Pegou ${widget?.label ?? 'o widget'}. Arraste para um espaço livre e solte.`
    },
    onDragOver: ({ active, over }: DragOverEvent) => {
      const cell = parseCellDroppableId(over?.id)
      const widget = widgets.find(candidate => candidate.id === String(active.id))
      if (!cell || !widget) return 'Fora da grade.'
      return resolvePointerAnchor(widgets, widget, cell, cols)
        ? `Sobre a coluna ${cell.column + 1}, linha ${cell.row + 1}.`
        : 'Espaço indisponível.'
    },
    onDragEnd: ({ active, over }: DragEndEvent) => {
      const cell = parseCellDroppableId(over?.id)
      const widget = widgets.find(candidate => candidate.id === String(active.id))
      if (!cell || !widget || !resolvePointerAnchor(widgets, widget, cell, cols)) return 'Movimento cancelado.'
      return `Soltou ${widget.label ?? 'o widget'} na coluna ${cell.column + 1}, linha ${cell.row + 1}.`
    },
    onDragCancel: () => 'Movimento cancelado.',
  }), [widgets, cols])

  const gridLayerStyle: React.CSSProperties = {
    display: 'grid',
    gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
    gridTemplateRows: `repeat(${GRID_GEOMETRY.ROWS}, minmax(0, 1fr))`,
    gap: GRID_GEOMETRY.GAP,
    padding: GRID_GEOMETRY.PADDING,
    width: STAGE_W,
    height: STAGE_H,
    position: 'relative',
  }

  // Fantasma que segue o cursor no drag: mesmo widget, no tamanho real do palco,
  // reduzido pela escala do miniaturizador. O wrapper tem o tamanho JÁ escalado
  // para o dnd-kit posicionar sem distorção.
  const dragGhost = useMemo(() => {
    if (!draggingWidget || scale <= 0) return null
    const footprint = widgetFootprint(draggingWidget, cols)
    const size = (draggingWidget.size ?? DEFAULT_WIDGET_SIZE[draggingWidget.type] ?? 'small') as WidgetSize
    return {
      widget: draggingWidget,
      width: calcWidgetWidth(footprint.columns, cols),
      height: SIZE_HEIGHT[size] ?? GRID_GEOMETRY.ROW_HEIGHT,
    }
  }, [draggingWidget, cols, scale])

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={pointerWithin}
      measuring={{ strategy: MeasuringStrategy.Always, frequency: 'optimized' }}
      accessibility={{ announcements }}
      onDragStart={handleDragStart}
      onDragOver={handleDragOver}
      onDragEnd={handleDragEnd}
      onDragCancel={handleDragCancel}
    >
      <div
        ref={ref}
        className="device-miniature"
        style={{
          width: '100%',
          height: Math.round(STAGE_H * scale),
        }}
      >
        {scale > 0 && (
          <div
            className="device-miniature__scale-layer"
            data-dragging={draggingId ? 'true' : undefined}
            data-header={header ? 'true' : undefined}
            style={{
              ...DEVICE_CSS_VARS_STYLE,
              width: STAGE_W,
              height: stageHeight,
              transform: `scale(${scale})`,
              transformOrigin: 'top left',
              position: 'relative',
            }}
          >
            {header}
            <div
              className="device-miniature__grid-layer"
              style={gridLayerStyle}
            >
              <DeviceMiniatureGrid
                widgets={widgets}
                columns={cols}
                uiScale={uiScale}
                selectedWidgetId={selectedWidgetId}
                confirmedWidgetId={confirmedWidgetId}
                onSelectWidget={onSelectWidget}
                onEditConfig={onEditConfig}
                dragEnabled={dragEnabled}
              />
              {dragEnabled && (
                <div
                  className="device-miniature__move-targets device-miniature__move-targets--drag"
                  aria-hidden="true"
                  style={gridLayerStyle}
                >
                  {Array.from({ length: GRID_GEOMETRY.ROWS * cols }, (_, index) => {
                    const column = index % cols
                    const row = Math.floor(index / cols)
                    return (
                      <DropCell
                        key={`${column}:${row}`}
                        column={column}
                        row={row}
                      />
                    )
                  })}
                  {draggingWidget && previewAnchor && (
                    <DropPreview widget={draggingWidget} anchor={previewAnchor} columns={cols} />
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
      {dragGhost && createPortal(
        <DragOverlay modifiers={[centerOnPointer]} dropAnimation={null}>
          <div
            className="device-miniature__drag-ghost"
            style={{
              width: Math.round(dragGhost.width * scale),
              height: Math.round(dragGhost.height * scale),
              // Sem captura de ponteiro: o dnd-kit precisa resolver a célula sob
              // o cursor, e o ghost (portal) ficaria por cima dela.
              pointerEvents: 'none',
            }}
          >
            <div
              style={{
                ...DEVICE_CSS_VARS_STYLE,
                width: dragGhost.width,
                height: dragGhost.height,
                transform: `scale(${scale})`,
                transformOrigin: 'top left',
              }}
            >
              <DeviceWidget widget={dragGhost.widget} currentColumns={cols} uiScale={uiScale} />
            </div>
          </div>
        </DragOverlay>,
        document.body,
      )}
    </DndContext>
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
