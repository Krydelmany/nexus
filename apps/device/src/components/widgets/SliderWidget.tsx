import type { ActionPayload, SliderWidget as SliderWidgetData } from 'shared-types'
import { TouchSlider } from './TouchSlider'

/**
 * SliderWidget — Audio mixing desk personality.
 * The slider track glows with the green accent. A large value display
 * sits front-and-center. Min/Max bounds are shown as subtle ticks.
 */
export function SliderWidget({ widget, onAction }: { widget: SliderWidgetData, onAction: (a: ActionPayload) => void }) {
  const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
  const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`
  const pct = widget.max > widget.min
    ? ((widget.value - widget.min) / (widget.max - widget.min)) * 100
    : 0

  const handleChangeEnd = (v: number) => {
    const raw = Math.round(widget.min + (v / 100) * (widget.max - widget.min))
    onAction({ ...widget.action, args: { value: raw } })
  }

  const green = 'var(--slider-accent, var(--spotify-green))'

  return (
    <div
      className="widget-card border flex flex-col h-full relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        // Orçamento da célula de 100px: header 16 + valor 36 + trilho 14 ≤ 80
        padding: '10px 14px',
        overflow: 'hidden',
      }}
    >
      {/* Header */}
      <div className="flex items-center gap-2 mb-1">
        <span
          style={{
            color: 'var(--text-tertiary)',
            fontFamily: 'var(--font-sans)',
            fontSize: S(11),
            fontWeight: 500,
            flex: 1,
          }}
        >
          {widget.label}
        </span>
      </div>

      {/* Large centered value */}
      <div className="flex-1 flex items-center justify-center">
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: P(36),
            fontWeight: 600,
            color: 'var(--text-primary)',
            fontFeatureSettings: '"tnum"',
            letterSpacing: '-0.04em',
            lineHeight: 1,
          }}
        >
          {widget.value}
        </span>
      </div>

      {/* Slider track — thicker for touch */}
      <div className="flex items-center gap-3 mt-auto">
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(9), color: 'var(--text-disabled)' }}>
          {widget.min}
        </span>
        <div className="flex-1">
          <TouchSlider
            value={pct}
            fillColor={green}
            trackColor="var(--surface-3)"
            height="8px"
            knob={false}
            onChange={() => {}}
            onChangeEnd={handleChangeEnd}
          />
        </div>
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(9), color: 'var(--text-disabled)' }}>
          {widget.max}
        </span>
      </div>
    </div>
  )
}
