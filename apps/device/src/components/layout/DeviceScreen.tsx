import type { DeviceLayout, ActionPayload, HtmlWidget } from 'shared-types'
import { WidgetRenderer } from '../widgets/WidgetRenderer'

type DeviceScreenProps = {
  layout: DeviceLayout | null
  connected: boolean
  onAction: (action: ActionPayload) => void
  onConfigEdit: (widget: HtmlWidget) => void
}

export function DeviceScreen({ layout, connected, onAction, onConfigEdit }: DeviceScreenProps) {
  const columns = layout?.columns || 2
  const rows = layout?.rows || 4  // Default 4 rows para Raspberry Pi

  return (
    <div className="flex flex-col h-screen" style={{ background: 'var(--bg)' }}>
      <div className="flex-1 overflow-y-auto nexus-scroll p-2.5">
        {!layout ? (
          <div className="flex items-center justify-center h-full text-center">
            <div>
              <div className="text-2xl mb-2">📱</div>
              <p className="text-xs" style={{ color: 'var(--text-disabled)' }}>Aguardando layout...</p>
              <p className="text-[10px] mt-1" style={{ color: 'var(--text-disabled)' }}>Configure via Desktop</p>
            </div>
          </div>
        ) : (
          <div
            className="grid gap-2 h-full"
            style={{
              gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
              gridAutoRows: 'minmax(120px, auto)',
              alignContent: 'start',
            }}
          >
            {layout.widgets.map((w, idx) => (
              <WidgetRenderer key={w.id || idx} widget={w} onAction={onAction} layoutColumns={columns} onConfigEdit={onConfigEdit} />
            ))}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between px-3 py-1.5 shrink-0 border-t" style={{ borderColor: 'var(--border)' }}>
        <div className="flex items-center gap-1.5">
          <span className={`w-1.5 h-1.5 rounded-full ${connected ? 'bg-green-500' : 'bg-red-500'}`} />
          <span className="text-[10px]" style={{ color: 'var(--text-disabled)' }}>
            {connected ? 'Nexus Core' : 'Offline'}
          </span>
        </div>
        <span className="text-[10px]" style={{ color: 'var(--text-disabled)', fontFamily: 'var(--font-mono)' }}>
          {layout ? `${layout.widgets.length} widget${layout.widgets.length !== 1 ? 's' : ''} • ${columns}×${rows}` : '—'}
        </span>
      </div>
    </div>
  )
}