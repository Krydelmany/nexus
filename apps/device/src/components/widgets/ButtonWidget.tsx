import type { ActionPayload, ButtonWidget as ButtonWidgetData } from 'shared-types'

export function ButtonWidget({ widget, onAction }: { widget: ButtonWidgetData, onAction: (a: ActionPayload) => void }) {
  return (
    <button
      onClick={() => onAction(widget.action)}
      className="widget-card w-full h-full flex flex-col items-center justify-center p-4 rounded-xl border cursor-pointer active:scale-95 transition-transform"
      style={{
        background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(124, 110, 240, 0.04) 100%)',
        borderColor: 'rgba(255,255,255,0.04)',
      }}
    >
      {widget.icon && <span className="text-2xl mb-1">{widget.icon}</span>}
      <span className="text-xs font-medium" style={{ color: 'var(--text-primary)' }}>{widget.label}</span>
    </button>
  )
}
