import { useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import {
  DEFAULT_WIDGET_SIZE,
  GRID_GEOMETRY,
  WIDGET_SIZE_DIMENSIONS,
  getEffectiveWidgetCols,
  type Widget,
} from 'shared-types'
import type { QuickActionResult, UserProfile } from '../../types/desktop'
import { DeviceMiniature } from '../widgets/DeviceMiniature'
import { canMoveWidgetTo } from './widgetPlacement'
import { StageRuler } from './StageRuler'
import { StudioStatusBar } from './StudioStatusBar'
import type { ToastKind } from './StudioToast'

export interface DeviceWorkspaceProps {
  widgets: Widget[]
  columns: number
  uiScale: number
  selectedWidgetId: string | null
  confirmedWidgetId?: string | null
  connected?: boolean
  activeProfile?: UserProfile | null
  onSelectWidget: (widgetId: string) => void
  onMoveWidget?: (widgetId: string, gridColumn: number, gridRow: number) => Promise<QuickActionResult>
  onNotify?: (kind: ToastKind, text: string) => void
  /** Uma prévia (skin ou tamanho) está no palco, ainda não aplicada. */
  previewLabel?: string | null
}

const DRAG_HINT_KEY = 'nexus.studio.drag-hint-seen'

function rangeLabel(from: number, to: number): string {
  return from === to ? String(from) : `${from}–${to}`
}

function PositionRuler({
  columns,
  selectedWidget,
}: {
  columns: number
  selectedWidget: Widget | null
}) {
  const size = selectedWidget?.size ?? (selectedWidget ? DEFAULT_WIDGET_SIZE[selectedWidget.type] : null)
  const footprint = size ? WIDGET_SIZE_DIMENSIONS[size] : null
  const effectiveCols = selectedWidget ? getEffectiveWidgetCols(selectedWidget, columns) : null
  const position = selectedWidget && footprint && effectiveCols !== null
    ? `Colunas ${rangeLabel((selectedWidget.gridColumn ?? 0) + 1, (selectedWidget.gridColumn ?? 0) + effectiveCols)} · linhas ${rangeLabel((selectedWidget.gridRow ?? 0) + 1, (selectedWidget.gridRow ?? 0) + footprint.rows)}`
    : null

  return (
    <div className="device-workspace__ruler" aria-live="polite">
      <span>{GRID_GEOMETRY.STAGE_WIDTH} × {GRID_GEOMETRY.STAGE_HEIGHT}</span>
      <span>Grade {columns}×{GRID_GEOMETRY.ROWS}</span>
      {position && <strong>{position}</strong>}
    </div>
  )
}

/**
 * Coluna central do estúdio: a bancada. O painel do device aparece 1:1 (com a
 * régua de status real), com as réguas de calibragem nas bordas da grade.
 * Ações vivem na barra superior; o inspetor é coluna própria.
 */
export function DeviceWorkspace({
  widgets,
  columns,
  uiScale,
  selectedWidgetId,
  confirmedWidgetId,
  connected = false,
  activeProfile,
  onSelectWidget,
  onMoveWidget,
  onNotify,
  previewLabel = null,
}: DeviceWorkspaceProps) {
  const [movePending, setMovePending] = useState(false)
  // Contador (não booleano): permite mover outro widget enquanto um anterior
  // ainda confirma no socket, sem liberar o mesmo widget duas vezes.
  const pendingMovesRef = useRef(0)
  const [hintVisible, setHintVisible] = useState(
    () => typeof window !== 'undefined' && window.localStorage.getItem(DRAG_HINT_KEY) !== 'true',
  )
  const selectedWidget = selectedWidgetId
    ? widgets.find(widget => widget.id === selectedWidgetId) ?? null
    : null

  const handleMove = async (widgetId: string, gridColumn: number, gridRow: number) => {
    if (!onMoveWidget) return
    const widget = widgets.find(candidate => candidate.id === widgetId)
    if (!widget) return
    pendingMovesRef.current += 1
    setMovePending(true)
    try {
      const result = await onMoveWidget(widget.id, gridColumn, gridRow)
      if (result.status === 'success') {
        setHintVisible(false)
        window.localStorage.setItem(DRAG_HINT_KEY, 'true')
        return
      }
      onNotify?.('error', result.message ?? 'Esse espaço não está disponível.')
    } catch {
      onNotify?.('error', 'Não foi possível mover o widget.')
    } finally {
      pendingMovesRef.current = Math.max(0, pendingMovesRef.current - 1)
      setMovePending(pendingMovesRef.current > 0)
    }
  }

  // Teclado: com o palco focado, as setas movem o widget selecionado célula a
  // célula (mesma matemática do arrasto — não precisa entrar num "modo mover").
  const handleStageKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (!selectedWidget || !onMoveWidget || movePending) return
    const directions: Record<string, [number, number]> = {
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
    }
    const direction = directions[event.key]
    if (!direction) return
    event.preventDefault()
    const column = (selectedWidget.gridColumn ?? 0) + direction[0]
    const row = (selectedWidget.gridRow ?? 0) + direction[1]
    if (canMoveWidgetTo(widgets, selectedWidget, columns, column, row)) {
      void handleMove(selectedWidget.id, column, row)
    }
  }

  return (
    <section className="device-workspace" aria-label="Palco do device">
      <div
        className="device-workspace__stage"
        id="studio-device-stage"
        tabIndex={selectedWidget ? 0 : undefined}
        onKeyDown={handleStageKeyDown}
        aria-label={selectedWidget
          ? `Palco do device. ${selectedWidget.label ?? 'Widget'} selecionado. Use as setas para mover.`
          : 'Palco do device'}
      >
        <div className="device-workspace__bench">
          <StageRuler columns={columns} selectedWidget={selectedWidget} />
          <div className="device-workspace__device-frame">
            <PositionRuler
              columns={columns}
              selectedWidget={selectedWidget}
            />
            <div className="device-workspace__screen" data-previewing={previewLabel ? 'true' : undefined}>
              {previewLabel && (
                <span className="device-workspace__preview-badge" role="status">
                  {previewLabel} <span>· clique para aplicar</span>
                </span>
              )}
              {widgets.length === 0 ? (
                <div className="device-workspace__empty">
                  <strong>Escolha um widget na biblioteca</strong>
                  <p>Ele aparece aqui em 1:1 com o device; arraste para mover.</p>
                </div>
              ) : (
                <DeviceMiniature
                  widgets={widgets}
                  columns={columns}
                  uiScale={uiScale}
                  selectedWidgetId={selectedWidgetId}
                  confirmedWidgetId={confirmedWidgetId}
                  onSelectWidget={onSelectWidget}
                  onMoveWidget={(widgetId, gridColumn, gridRow) => { void handleMove(widgetId, gridColumn, gridRow) }}
                  header={(
                    <StudioStatusBar
                      connected={connected}
                      profile={activeProfile}
                    />
                  )}
                />
              )}
            </div>
          </div>
          {hintVisible && widgets.length > 0 && (
            <p className="device-workspace__hint">
              Arraste um widget para mover · setas também movem com o palco selecionado
            </p>
          )}
        </div>
      </div>
    </section>
  )
}
