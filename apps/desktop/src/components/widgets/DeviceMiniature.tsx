import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'
import {
  DndContext,
  DragOverlay,
  PointerSensor,
  useDraggable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragMoveEvent,
  type DragStartEvent,
  type Modifier,
} from '@dnd-kit/core'
import type { HtmlWidget, Widget, WidgetSize } from 'shared-types'
import {
  DEVICE_THEME_TOKENS,
  DEVICE_THEME_TOKENS_LIGHT,
  GRID_GEOMETRY,
  SIZE_HEIGHT,
  WIDGET_SIZE_DIMENSIONS,
  DEFAULT_WIDGET_SIZE,
  calcWidgetWidth,
  keepsDarkSurface,
} from 'shared-types'
import { DeviceWidget } from './DeviceWidget'
import { useDeviceAppearance, type DeviceAppearance } from '../../hooks/useDeviceAppearance'
import './device-miniature.css'
import { DEVICE_CSS_VARS_STYLE } from '../../utils/deviceTokens'
import { WIDGET_SIZE_LABELS, WIDGET_TYPE_LABELS } from '../widget-studio/widgetCatalog'
import {
  anchorFromPoint,
  dropPreviewRect,
  pointerFromDrag,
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
  if (!activeNodeRect || !activatorEvent || !('clientX' in activatorEvent)) return transform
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
  mode?: DeviceAppearance['mode']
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
  mode: DeviceAppearance['mode']
  columns: number
  uiScale: number
  selected: boolean
  confirmed: boolean
  /** Recebe o ID do widget (não o objeto) — o estado do estúdio guarda ids. */
  onSelectWidget?: (widgetId: string) => void
  onEditConfig?: (widget: HtmlWidget) => void
}

// Como no WidgetRenderer do device: no modo claro, skins e HTML com cor fixa
// continuam com os tokens escuros (foram desenhados para o fundo escuro).
function cellTokens(widget: Widget, mode: DeviceAppearance['mode']): React.CSSProperties {
  return mode === 'light' && keepsDarkSurface(widget) ? DEVICE_THEME_TOKENS as React.CSSProperties : {}
}

function selectionLabel(widget: Widget): string {
  const size = (widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small') as WidgetSize
  const typeLabel = WIDGET_TYPE_LABELS[widget.type] ?? widget.type
  return `Selecionar ${widget.label ?? typeLabel}, tamanho ${WIDGET_SIZE_LABELS[size] ?? size}`
}

function WidgetCellContent({ widget, mode, columns, uiScale, selected, onSelectWidget, onEditConfig }: WidgetCellProps) {
  return (
    <>
      <DeviceWidget
        widget={widget}
        currentColumns={columns}
        uiScale={uiScale}
        onEditConfig={onEditConfig}
        mode={mode}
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
  const { widget, columns, selected, confirmed, mode } = props
  return (
    <div
      className="device-miniature__cell"
      data-widget-id={widget.id}
      data-selected={selected}
      data-confirmed={confirmed}
      style={{ ...cellTokens(widget, mode), ...gridPlacement(widget, columns), minWidth: 0, minHeight: 0 }}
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
  const { widget, columns, selected, confirmed, mode } = props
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
      style={{ ...cellTokens(widget, mode), ...gridPlacement(widget, columns), minWidth: 0, minHeight: 0, touchAction: 'none' }}
    >
      <WidgetCellContent {...props} />
    </div>
  )
}

export function DeviceMiniatureGrid({
  widgets,
  mode = 'dark',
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
      mode,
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
  showGrid = false,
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
  /** Desenha as células vazias da grade por baixo dos widgets. */
  showGrid?: boolean
}) {
  // Modo claro/escuro e estilo de fundo escolhidos para o device (Configurações).
  const appearance = useDeviceAppearance()
  // Com cabeçalho o palco tem a altura real (800×480); sem ele, só a grade.
  const stageHeight = header ? GRID_GEOMETRY.STAGE_HEIGHT : STAGE_H
  const { ref, scale } = useFitScale(STAGE_W, stageHeight, 'width')
  const cols = Math.max(2, columns)

  // Drag direto no canvas (dnd-kit). O destino NÃO usa o `over` do dnd-kit: com
  // o palco escalado por transform a colisão fica instável (delta preso no zero),
  // então a célula vem da geometria real da grade sob o ponteiro.
  const dragEnabled = Boolean(onMoveWidget)
  const [draggingId, setDraggingId] = useState<string | null>(null)
  const [previewAnchor, setPreviewAnchor] = useState<CellAnchor | null>(null)
  const previewAnchorRef = useRef<CellAnchor | null>(null)
  const gridRef = useRef<HTMLDivElement | null>(null)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }))

  const draggingWidget = draggingId
    ? widgets.find(widget => widget.id === draggingId) ?? null
    : null

  const cellFromDragEvent = (
    event: DragStartEvent | DragMoveEvent | DragEndEvent,
  ): CellAnchor | null => {
    const node = gridRef.current
    const point = pointerFromDrag(event.activatorEvent, 'delta' in event ? event.delta : { x: 0, y: 0 })
    if (!node || !point) return null
    return anchorFromPoint(point, node.getBoundingClientRect(), cols)
  }

  // Resolve a âncora final (centralizada no ponteiro, com fallback na célula).
  const anchorForWidget = (widget: Widget, cell: CellAnchor | null) =>
    cell ? resolvePointerAnchor(widgets, widget, cell, cols) : null

  const setPreview = (anchor: CellAnchor | null) => {
    previewAnchorRef.current = anchor
    setPreviewAnchor(anchor)
  }

  const handleDragStart = (event: DragStartEvent) => {
    setDraggingId(String(event.active.id))
    setPreview(null)
  }

  const handleDragMove = (event: DragMoveEvent) => {
    const widget = widgets.find(candidate => candidate.id === String(event.active.id)) ?? null
    if (!widget) return
    const next = anchorForWidget(widget, cellFromDragEvent(event))
    // Fora da grade mantém o último alvo válido — soltar ali ainda encaixa.
    if (next) setPreview(next)
  }

  const handleDragEnd = (event: DragEndEvent) => {
    const widget = widgets.find(candidate => candidate.id === String(event.active.id)) ?? null
    const anchor = widget
      ? anchorForWidget(widget, cellFromDragEvent(event)) ?? previewAnchorRef.current
      : null
    setDraggingId(null)
    setPreview(null)
    if (!anchor || !widget || !onMoveWidget) return
    if (resolveDropAnchor(widgets, widget, anchor, cols)) {
      onMoveWidget(widget.id, anchor.column, anchor.row)
    }
  }

  const handleDragCancel = () => {
    setDraggingId(null)
    setPreview(null)
  }

  // Anúncios em pt-BR para leitores de tela. O dnd-kit entrega só {active, over}
  // aqui (sem delta), então a célula vem da última âncora válida do arrasto.
  const announcements = useMemo(() => {
    const labelOf = (activeId: string | number) =>
      widgets.find(candidate => candidate.id === String(activeId))?.label ?? 'o widget'
    const describe = () => {
      const cell = previewAnchorRef.current
      return cell ? `Sobre a coluna ${cell.column + 1}, linha ${cell.row + 1}.` : 'Fora da grade.'
    }
    return {
      onDragStart: ({ active }: DragStartEvent) =>
        `Pegou ${labelOf(active.id)}. Arraste para um espaço livre e solte.`,
      onDragMove: describe,
      onDragOver: describe,
      // No fim o movimento já foi aplicado: descreve o destino alcançado.
      onDragEnd: ({ active }: DragEndEvent) => {
        const cell = previewAnchorRef.current
        return cell
          ? `Soltou ${labelOf(active.id)} na coluna ${cell.column + 1}, linha ${cell.row + 1}.`
          : 'Movimento cancelado.'
      },
      onDragCancel: () => 'Movimento cancelado.',
    }
  }, [widgets, cols])

  // A grade do palco (as células reais dos widgets). `position: relative` para
  // ancorar a camada de drop, que é absoluta e NÃO pode virar item do grid —
  // senão ela cai numa linha implícita e espreme as 4 linhas explícitas a 0.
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
      accessibility={{ announcements }}
      onDragStart={handleDragStart}
      onDragMove={handleDragMove}
      onDragEnd={handleDragEnd}
      onDragCancel={handleDragCancel}
    >
      <div
        ref={ref}
        className="device-miniature"
        style={{
          width: '100%',
          height: Math.round(stageHeight * scale),
        }}
      >
        {scale > 0 && (
          <div
            className="device-miniature__scale-layer"
            data-dragging={draggingId ? 'true' : undefined}
            data-header={header ? 'true' : undefined}
            data-mode={appearance.mode}
            data-background={appearance.background}
            style={{
              ...DEVICE_CSS_VARS_STYLE,
              ...(appearance.mode === 'light' ? DEVICE_THEME_TOKENS_LIGHT as React.CSSProperties : {}),
              // Mesma tela do DeviceScreen: cor de fundo do tema + estilo do fundo (CSS).
              backgroundColor: 'var(--bg)',
              colorScheme: appearance.mode,
              width: STAGE_W,
              height: stageHeight,
              transform: `scale(${scale})`,
              transformOrigin: 'top left',
              position: 'relative',
            }}
          >
            {header}
            <div
              ref={gridRef}
              className="device-miniature__grid-layer"
              style={gridLayerStyle}
            >
              {showGrid && (
                <div className="device-miniature__grid-guide" aria-hidden="true" style={{ ...gridLayerStyle, position: 'absolute', inset: 0 }}>
                  {Array.from({ length: cols * GRID_GEOMETRY.ROWS }, (_, index) => <span key={index} />)}
                </div>
              )}
              <DeviceMiniatureGrid
                widgets={widgets}
                mode={appearance.mode}
                columns={cols}
                uiScale={uiScale}
                selectedWidgetId={selectedWidgetId}
                confirmedWidgetId={confirmedWidgetId}
                onSelectWidget={onSelectWidget}
                onEditConfig={onEditConfig}
                dragEnabled={dragEnabled}
              />
              {dragEnabled && draggingWidget && previewAnchor && (
                <DropPreview widget={draggingWidget} anchor={previewAnchor} columns={cols} />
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

/**
 * Um tamanho de widget DENTRO da grade do device, em escala comum.
 *
 * `WidgetMiniature` escala cada widget para encher o próprio quadrado, então 1×1 e
 * 4×3 ficavam iguais e o tamanho real se perdia. Aqui todo quadrado desenha a grade
 * inteira (4 colunas × 4 linhas, a do device) na mesma escala, com o widget ocupando
 * só o seu footprint: o tamanho se lê pela proporção ocupada, não pelo conteúdo.
 */
export function WidgetSizeMiniature({ widget, size, columns = 4, blocked = false }: {
  widget: Widget
  size: WidgetSize
  columns?: number
  /** O Core recusou este tamanho (não cabe): o footprint aparece riscado. */
  blocked?: boolean
}) {
  const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size] ?? { cols: 1, rows: 1 }
  const span = Math.min(cols, columns)
  const rowSpan = Math.min(rows, GRID_GEOMETRY.ROWS)
  const { ref, scale } = useFitScale(GRID_GEOMETRY.TOTAL_WIDTH, GRID_GEOMETRY.GRID_HEIGHT, 'width')
  const previewWidget = { ...widget, size } as Widget

  return (
    <div
      ref={ref}
      className="size-miniature"
      data-blocked={blocked || undefined}
      style={{ width: '100%', height: Math.round(GRID_GEOMETRY.GRID_HEIGHT * scale) }}
    >
      {scale > 0 && (
        <div
          className="size-miniature__layer"
          style={{
            ...DEVICE_CSS_VARS_STYLE,
            width: GRID_GEOMETRY.TOTAL_WIDTH,
            height: GRID_GEOMETRY.GRID_HEIGHT,
            gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
            gridTemplateRows: `repeat(${GRID_GEOMETRY.ROWS}, minmax(0, 1fr))`,
            gap: GRID_GEOMETRY.GAP,
            transform: `scale(${scale})`,
          }}
        >
          {Array.from({ length: columns * GRID_GEOMETRY.ROWS }, (_, index) => (
            <span
              key={index}
              className="size-miniature__cell"
              style={{ gridColumn: (index % columns) + 1, gridRow: Math.floor(index / columns) + 1 }}
            />
          ))}
          <div
            className="size-miniature__widget"
            style={{ gridColumn: `1 / span ${span}`, gridRow: `1 / span ${rowSpan}` }}
          >
            <DeviceWidget widget={previewWidget} currentColumns={columns} />
          </div>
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
