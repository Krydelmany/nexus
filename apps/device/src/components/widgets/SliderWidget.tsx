import type { ActionPayload, SliderWidget as SliderWidgetData } from 'shared-types'
import { TouchSlider } from './TouchSlider'

/**
 * SliderWidget — Audio mixing desk personality.
 * The slider track glows with the green accent. A large value display
 * sits front-and-center. Min/Max bounds are shown as subtle ticks.
 */
export function SliderWidget({ widget, onAction }: { widget: SliderWidgetData, onAction: (a: ActionPayload) => void }) {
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
      className="widget-card rounded-[16px] border flex flex-col h-full relative"
      style={{
        background: `
          linear-gradient(170deg,
            color-mix(in srgb, ${green} 4%, transparent) 0%,
            var(--surface-1) 35%,
            rgba(17, 17, 19, 0.97) 100%
          )
        `,
        borderColor: `color-mix(in srgb, ${green} 10%, transparent)`,
        padding: '14px 16px',
      }}
    >
      {/* Green glow line */}
      <div
        style={{
          position: 'absolute',
          top: 0, left: '20%', right: '20%',
          height: 1,
          background: `linear-gradient(90deg, transparent, ${green}, transparent)`,
          borderRadius: 1,
          opacity: 0.3,
        }}
      />

      {/* Header */}
      <div className="flex items-center gap-2 mb-1">
        <svg
          width="13" height="13" viewBox="0 0 24 24"
          fill="none" stroke={green} strokeWidth="2"
          style={{ flexShrink: 0 }}
        >
          <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
          <path d="M15.54 8.46a5 5 0 0 1 0 7.07" strokeLinecap="round" />
        </svg>
        <span
          style={{
            color: 'var(--text-tertiary)',
            fontFamily: 'var(--font-sans)',
            fontSize: 11,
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
            fontSize: 36,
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
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 9, color: 'var(--text-disabled)' }}>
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
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 9, color: 'var(--text-disabled)' }}>
          {widget.max}
        </span>
      </div>
    </div>
  )
}
