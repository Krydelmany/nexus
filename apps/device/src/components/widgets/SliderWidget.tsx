import type { ActionPayload, SliderWidget as SliderWidgetData } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { TouchSlider } from './TouchSlider'
import { Nameplate, Readout } from './InstrumentParts'
import { getWidgetForm } from './widgetForm'

/**
 * SliderWidget — mesa de mixagem / instrumento de curso.
 *
 * Gramática de precisão: nameplate (rótulo + % do curso em mono), leitura central
 * grande e trilho calibrado com cursor (notch) sempre visível na posição atual.
 * Em cards altos, o trilho engrossa e ganha legenda de ajuste — o espaço extra
 * vira clareza, não decoração.
 */
export function SliderWidget({ widget, onAction }: { widget: SliderWidgetData, onAction: (a: ActionPayload) => void }) {
  const form = getWidgetForm(widget)
  const pct = widget.max > widget.min
    ? ((widget.value - widget.min) / (widget.max - widget.min)) * 100
    : 0

  const handleChangeEnd = (v: number) => {
    const raw = Math.round(widget.min + (v / 100) * (widget.max - widget.min))
    onAction({ ...widget.action, args: { value: raw } })
  }

  const accent = 'var(--slider-accent, var(--accent))'
  const course = `${widget.min}–${widget.max}`

  return (
    <div
      className="widget-card h-full border flex flex-col relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        padding: form.roomy ? '14px 18px 12px' : '10px 14px',
        gap: form.roomy ? 10 : 6,
        overflow: 'hidden',
      }}
    >
      <Nameplate
        label={widgetTitle('slider', widget.label)}
        meta={`${Math.round(pct)}%`}
        metaColor={accent}
      />

      <div
        className="flex-1 flex items-center"
        style={{ minHeight: 0, justifyContent: form.wide ? 'flex-start' : 'center' }}
      >
        <Readout
          value={widget.value}
          valueSize={form.single ? (form.narrow ? 30 : 34) : form.roomy ? 56 : 44}
          scale="primary"
          title={String(widget.value)}
        />
      </div>

      <div className="flex items-center" style={{ gap: 10, flexShrink: 0 }}>
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 'calc(9px * var(--ui-scale, 1))', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
          {widget.min}
        </span>
        <TouchSlider
          value={pct}
          fillColor={accent}
          trackColor="var(--surface-3)"
          height={form.roomy ? '10px' : '8px'}
          knob={true}
          cursor={true}
          onChange={() => {}}
          onChangeEnd={handleChangeEnd}
        />
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 'calc(9px * var(--ui-scale, 1))', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
          {widget.max}
        </span>
      </div>

      {form.roomy && (
        <span
          className="text-center"
          style={{
            fontFamily: 'var(--font-sans)',
            fontSize: 'calc(10px * var(--ui-scale, 1))',
            color: 'var(--text-disabled)',
            letterSpacing: '0.04em',
            flexShrink: 0,
          }}
        >
          Arraste para ajustar · curso {course}
        </span>
      )}
    </div>
  )
}
