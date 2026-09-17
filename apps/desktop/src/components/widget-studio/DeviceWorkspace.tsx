import { useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  DEFAULT_WIDGET_SIZE,
  GRID_GEOMETRY,
  WIDGET_SIZE_DIMENSIONS,
  type Widget,
} from 'shared-types'
import type { QuickActionResult } from '../../types/desktop'
import { DeviceMiniature } from '../widgets/DeviceMiniature'
import { DeviceMobileQrButton } from './DeviceMobileQrButton'

export interface DeviceWorkspaceProps {
  widgets: Widget[]
  columns: number
  uiScale: number
  selectedWidgetId: string | null
  confirmedWidgetId?: string | null
  onSelectWidget: (widgetId: string) => void
  onOpenCatalog: () => void
  onMoveWidget?: (widgetId: string, gridColumn: number, gridRow: number) => Promise<QuickActionResult>
  onUndo?: () => Promise<QuickActionResult>
  onRedo?: () => Promise<QuickActionResult>
  inspector: ReactNode
}

function EmptyDevice({ onOpenCatalog }: { onOpenCatalog: () => void }) {
  return (
    <div className="device-workspace__empty">
      <strong>Adicione seu primeiro widget</strong>
      <p>Comece pelo widget que você quer ter à mão no device.</p>
      <button type="button" onClick={onOpenCatalog}>
        Adicionar widget
      </button>
    </div>
  )
}

function PositionRuler({
  columns,
  selectedWidget,
  confirmedWidgetId,
}: {
  columns: number
  selectedWidget: Widget | null
  confirmedWidgetId?: string | null
}) {
  const size = selectedWidget?.size ?? (selectedWidget ? DEFAULT_WIDGET_SIZE[selectedWidget.type] : null)
  const footprint = size ? WIDGET_SIZE_DIMENSIONS[size] : null
  const position = selectedWidget && footprint
    ? `C${(selectedWidget.gridColumn ?? 0) + 1}–${(selectedWidget.gridColumn ?? 0) + footprint.cols} · L${(selectedWidget.gridRow ?? 0) + 1}–${(selectedWidget.gridRow ?? 0) + footprint.rows} · ${footprint.cols}×${footprint.rows}`
    : null

  return (
    <div className="device-workspace__ruler" aria-live="polite">
      <span>800 × 480</span>
      <span>Grade {columns}×{GRID_GEOMETRY.ROWS}</span>
      <strong>{position ?? 'Selecione um widget para ver sua posição'}</strong>
      {selectedWidget && confirmedWidgetId === selectedWidget.id && <em>Sincronizado</em>}
    </div>
  )
}

export function DeviceWorkspace({
  widgets,
  columns,
  uiScale,
  selectedWidgetId,
  confirmedWidgetId,
  onSelectWidget,
  onOpenCatalog,
  onMoveWidget,
  onUndo,
  onRedo,
  inspector,
}: DeviceWorkspaceProps) {
  const [movingWidgetId, setMovingWidgetId] = useState<string | null>(null)
  const [movePending, setMovePending] = useState(false)
  const [historyPending, setHistoryPending] = useState(false)
  const [workspaceMessage, setWorkspaceMessage] = useState<string | null>(null)
  const movePendingRef = useRef(false)
  const historyPendingRef = useRef(false)
  const selectedWidget = selectedWidgetId
    ? widgets.find(widget => widget.id === selectedWidgetId) ?? null
    : null

  const runHistoryOperation = async (operation: (() => Promise<QuickActionResult>) | undefined) => {
    if (!operation || historyPendingRef.current) return
    historyPendingRef.current = true
    setHistoryPending(true)
    try {
      const result = await operation()
      setWorkspaceMessage(result.status === 'success' ? 'Alteração restaurada no dispositivo.' : result.message ?? 'Não foi possível alterar o layout.')
    } catch {
      setWorkspaceMessage('Não foi possível alterar o layout.')
    } finally {
      historyPendingRef.current = false
      setHistoryPending(false)
    }
  }

  const handleMove = async (gridColumn: number, gridRow: number) => {
    if (!movingWidgetId || !onMoveWidget || movePendingRef.current) return
    const widget = widgets.find(candidate => candidate.id === movingWidgetId)
    if (!widget) return
    movePendingRef.current = true
    setMovePending(true)
    try {
      const result = await onMoveWidget(widget.id, gridColumn, gridRow)
      if (result.status === 'success') {
        setMovingWidgetId(null)
        setWorkspaceMessage(`${widget.label ?? 'Widget'} movido para o novo espaço.`)
        return
      }
      setWorkspaceMessage(result.message ?? 'Esse espaço não está disponível.')
    } catch {
      setWorkspaceMessage('Não foi possível mover o widget.')
    } finally {
      movePendingRef.current = false
      setMovePending(false)
    }
  }

  return (
    <div className="device-workspace">
      <div className="device-workspace__toolbar" aria-label="Ações do dispositivo">
        <button type="button" className="studio-button" onClick={onOpenCatalog}>
          Adicionar widget
        </button>
        {selectedWidget && onMoveWidget && (
          <button
            type="button"
            className="studio-button"
            aria-pressed={movingWidgetId === selectedWidget.id}
            disabled={movePending}
            onClick={() => {
              setMovingWidgetId(current => current === selectedWidget.id ? null : selectedWidget.id)
              setWorkspaceMessage(
                movingWidgetId === selectedWidget.id
                  ? 'Movimento cancelado.'
                  : `Escolha um espaço livre para ${selectedWidget.label ?? 'este widget'}.`,
              )
            }}
          >
            {movingWidgetId === selectedWidget.id ? 'Cancelar movimento' : 'Mover'}
          </button>
        )}
        {onUndo && (
          <button type="button" className="studio-button studio-button--quiet" disabled={historyPending} onClick={() => void runHistoryOperation(onUndo)}>
            {historyPending ? 'Atualizando…' : 'Desfazer'}
          </button>
        )}
        {onRedo && (
          <button type="button" className="studio-button studio-button--quiet" disabled={historyPending} onClick={() => void runHistoryOperation(onRedo)}>
            Refazer
          </button>
        )}
        <DeviceMobileQrButton />
        <span className="device-workspace__status" role="status" aria-live="polite">
          {workspaceMessage}
        </span>
      </div>
      <section className="device-workspace__stage" id="studio-device-stage" aria-label="Layout atual do device">
        <div className="device-workspace__device-frame">
          <PositionRuler
            columns={columns}
            selectedWidget={selectedWidget}
            confirmedWidgetId={confirmedWidgetId}
          />
          <div className="device-workspace__screen">
          {widgets.length === 0 ? (
            <EmptyDevice onOpenCatalog={onOpenCatalog} />
          ) : (
            <DeviceMiniature
              widgets={widgets}
              columns={columns}
              uiScale={uiScale}
              selectedWidgetId={selectedWidgetId}
              confirmedWidgetId={confirmedWidgetId}
              onSelectWidget={widget => {
                setMovingWidgetId(null)
                onSelectWidget(widget.id)
              }}
               movingWidgetId={movingWidgetId}
               movePending={movePending}
               onMoveWidget={(gridColumn, gridRow) => { void handleMove(gridColumn, gridRow) }}
            />
          )}
          </div>
        </div>
      </section>
      <aside className="device-workspace__inspector" aria-label="Inspetor do widget">
        {inspector}
      </aside>
    </div>
  )
}
