import type { ActionPayload, SliderWidget as SliderWidgetData } from 'shared-types'
import { TouchSlider } from './TouchSlider'

export function SliderWidget({ widget, onAction }: { widget: SliderWidgetData, onAction: (a: ActionPayload) => void }) {
  const pct = widget.max > widget.min
    ? ((widget.value - widget.min) / (widget.max - widget.min)) * 100
    : 0

  const handleChangeEnd = (v: number) => {
    const raw = Math.round(widget.min + (v / 100) * (widget.max - widget.min))
    onAction({ ...widget.action, args: { value: raw } })
  }

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col h-full"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(29, 185, 84, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--spotify-green)" strokeWidth="1.5">
          <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label}</span>
      </div>
      <div className="flex items-center gap-3">
        <TouchSlider
          value={pct}
          fillColor="var(--spotify-green)"
          trackColor="var(--surface-3)"
          height="6px"
          knob={false}
          onChange={() => {}}
          onChangeEnd={handleChangeEnd}
        />
        <span className="text-xs font-medium min-w-[24px] text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>{widget.value}</span>
      </div>
    </div>
  )
}
