import type { ReactNode } from 'react'
import type { Widget } from 'shared-types'
import { DeviceMiniature } from '../widgets/DeviceMiniature'

export interface DeviceWorkspaceProps {
  connected: boolean
  widgets: Widget[]
  columns: number
  uiScale: number
  selectedWidgetId: string | null
  confirmedWidgetId?: string | null
  onSelectWidget: (widgetId: string) => void
  onOpenCatalog: () => void
  inspector: ReactNode
}

function EmptyDevice({ onOpenCatalog }: { onOpenCatalog: () => void }) {
  return (
    <div className="device-workspace__empty">
      <span className="device-workspace__empty-label">Layout vazio</span>
      <strong>Adicione seu primeiro widget</strong>
      <p>Abra o catálogo para começar a compor o Nexus.</p>
      <button type="button" onClick={onOpenCatalog}>Abrir catálogo</button>
    </div>
  )
}

export function DeviceWorkspace({
  connected,
  widgets,
  columns,
  uiScale,
  selectedWidgetId,
  confirmedWidgetId,
  onSelectWidget,
  onOpenCatalog,
  inspector,
}: DeviceWorkspaceProps) {
  return (
    <div className="device-workspace">
      <section className="device-workspace__stage" aria-label="Layout atual do device">
        <div className="device-workspace__screen" data-connected={connected}>
          <div className="device-workspace__status-rail" aria-hidden="true">
            <span>NEXUS</span>
            <span>{connected ? 'DEVICE ONLINE' : 'DEVICE OFFLINE'}</span>
            <span>800 × 480</span>
          </div>
          {widgets.length === 0 ? (
            <EmptyDevice onOpenCatalog={onOpenCatalog} />
          ) : (
            <DeviceMiniature
              widgets={widgets}
              columns={columns}
              uiScale={uiScale}
              selectedWidgetId={selectedWidgetId}
              confirmedWidgetId={confirmedWidgetId}
              onSelectWidget={widget => onSelectWidget(widget.id)}
            />
          )}
        </div>
      </section>
      <aside className="device-workspace__inspector" aria-label="Inspetor do widget">
        {inspector}
      </aside>
    </div>
  )
}
