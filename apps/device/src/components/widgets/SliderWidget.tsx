import type { ActionPayload, SliderWidget as SliderWidgetData } from 'shared-types'

export function SliderWidget({ widget, onAction }: { widget: SliderWidgetData, onAction: (a: ActionPayload) => void }) {
  const pct = widget.max > widget.min ? ((widget.value - widget.min) / (widget.max - widget.min)) * 100 : 0

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col col-span-2"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(29, 185, 84, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--spotify-green)" strokeWidth="1.5">
          <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label}</span>
      </div>
      <div className="flex items-center gap-3">
        <div className="flex-1 h-1.5 rounded-full overflow-hidden cursor-pointer" style={{ background: 'var(--surface-3)' }}>
          <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: 'var(--spotify-green)' }} />
        </div>
        <span className="text-xs font-medium min-w-[24px] text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>{widget.value}</span>
      </div>
      <input
        type="range"
        min={widget.min}
        max={widget.max}
        defaultValue={widget.value}
        onChange={(e) => onAction({ ...widget.action, args: { value: e.target.value } })}
        className="w-full mt-2 h-1 appearance-none cursor-pointer opacity-0 absolute"
      />
    </div>
  )
}
