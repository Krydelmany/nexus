import type { BatteryWidget as BatteryWidgetData } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { BarMeter, Nameplate, Readout, WidgetEmpty } from './InstrumentParts'
import { S, getWidgetForm } from './widgetForm'

/**
 * BatteryWidget — bateria do host (psutil no backend).
 *
 * Host sem bateria física (desktop comum) cai no estado vazio explícito, não
 * num "0%" mentiroso. A cor comunica o nível: verde saudável, acento neutro,
 * vermelho em nível crítico; carregando usa o verde de energia.
 */

function batteryAccent(percent: number, plugged: boolean): string {
  if (plugged) return 'var(--success)'
  if (percent <= 15) return 'var(--error)'
  if (percent <= 30) return 'var(--timer-orange)'
  return 'var(--success)'
}

function formatTimeLeft(minutes: number | null | undefined, plugged: boolean): string {
  if (plugged) return 'Na tomada'
  if (minutes == null || !Number.isFinite(minutes)) return 'Tempo estimado indisponível'
  if (minutes < 60) return `~${Math.round(minutes)} min restantes`
  const h = Math.floor(minutes / 60)
  const m = Math.round(minutes % 60)
  return `~${h}h${m > 0 ? ` ${m}min` : ''} restantes`
}

export function BatteryWidget({ widget }: { widget: BatteryWidgetData }) {
  const form = getWidgetForm(widget)

  if (!widget.present) {
    return (
      <div
        className="widget-card h-full"
        style={{
          background: 'var(--surface-1)',
          border: '1px solid rgba(255,255,255,0.07)',
          padding: form.single ? '8px 12px' : 14,
        }}
      >
        <WidgetEmpty
          title="Sem bateria"
          hint={form.single ? undefined : 'Este host não tem bateria física'}
          compact={form.single}
        />
      </div>
    )
  }

  const percent = Math.max(0, Math.min(100, widget.percent ?? 0))
  const accent = batteryAccent(percent, Boolean(widget.plugged))
  const statusLabel = widget.plugged ? 'Carregando' : percent <= 15 ? 'Crítica' : 'Na bateria'

  const glyph = (
    <svg
      width={form.single ? 20 : 26}
      height={form.single ? 20 : 26}
      viewBox="0 0 24 24"
      fill="none"
      stroke={accent}
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ flexShrink: 0 }}
      aria-hidden="true"
    >
      <rect x="2" y="7" width="17" height="10" rx="2.5" />
      <path d="M21.5 10.5v3" />
      <rect x="4" y="9" width={Math.max(1.5, (percent / 100) * 13)} height="6" rx="1.2" fill={accent} stroke="none" />
      {widget.plugged && <path d="M11 5.5 8.5 9.5h3L9 13.5" stroke={accent} strokeWidth="1.6" />}
    </svg>
  )

  if (form.single) {
    return (
      <div
        className="widget-card h-full"
        style={{
          display: 'flex',
          flexDirection: 'column',
          gap: 2,
          padding: '8px 12px',
          background: 'var(--surface-1)',
          border: '1px solid rgba(255,255,255,0.07)',
        }}
      >
        <Nameplate label={widgetTitle('battery', widget.label)} meta={statusLabel} metaColor={accent} />
        <div className="flex-1 flex items-center" style={{ gap: S(8), minWidth: 0 }}>
          {glyph}
          <Readout
            value={Math.round(percent)}
            unit="%"
            valueSize={form.narrow ? 28 : 32}
            unitSize={12}
            accent={accent}
            scale="primary"
          />
        </div>
      </div>
    )
  }

  return (
    <div
      className="widget-card h-full"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        padding: form.roomy ? '16px 18px 14px' : 14,
        background: 'var(--surface-1)',
        border: `1px solid color-mix(in srgb, ${accent} ${percent <= 15 && !widget.plugged ? 40 : 14}%, transparent)`,
        transition: 'border-color 300ms ease',
      }}
    >
      <Nameplate label={widgetTitle('battery', widget.label)} meta={statusLabel} metaColor={accent} rule={form.roomy} />

      <div className="flex-1 flex items-center" style={{ gap: S(12), minWidth: 0 }}>
        {glyph}
        <Readout
          value={Math.round(percent)}
          unit="%"
          valueSize={form.roomy ? 58 : 44}
          unitSize={form.roomy ? 16 : 13}
          accent={accent}
          scale="primary"
        />
      </div>

      <div style={{ flexShrink: 0 }}>
        <BarMeter label="NÍVEL" pct={percent} accent={accent} labelWidth={34} />
        <div
          style={{
            marginTop: 5,
            fontFamily: 'var(--font-sans)',
            fontSize: S(10.5),
            color: 'var(--text-tertiary)',
          }}
        >
          {formatTimeLeft(widget.time_left_min, Boolean(widget.plugged))}
        </div>
      </div>
    </div>
  )
}
