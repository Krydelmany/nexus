import { useEffect, useMemo, useState } from 'react'
import type { ClockWidget as ClockWidgetData } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { Nameplate } from './InstrumentParts'
import { S, P, getWidgetForm } from './widgetForm'

/**
 * ClockWidget — relógio nativo com data.
 *
 * O horário é calculado no próprio device (sem tick do servidor): o backend só
 * guarda timezone/24h/segundos/data. O intervalo re-agenda conforme a precisão
 * visível — 1s com segundos, alinhado ao minuto sem eles.
 */

function formatParts(
  now: Date,
  timezone: string | null | undefined,
  use24h: boolean,
): { time: string; seconds: string | null; date: string; full: string } {
  try {
    const zone = timezone ? { timeZone: timezone } : {}
    const time = new Intl.DateTimeFormat('pt-BR', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: !use24h,
      ...zone,
    }).format(now)
    const seconds = new Intl.DateTimeFormat('pt-BR', {
      second: '2-digit',
      ...zone,
    }).format(now)
    const date = new Intl.DateTimeFormat('pt-BR', {
      weekday: 'short',
      day: '2-digit',
      month: 'short',
      ...zone,
    })
      .format(now)
      .replace(/\.$/, '')
      .replace(/,/g, ' ·')
      .toUpperCase()
    const full = new Intl.DateTimeFormat('pt-BR', {
      day: '2-digit',
      month: 'long',
      year: 'numeric',
      ...zone,
    }).format(now)
    return { time, seconds, date, full }
  } catch {
    return { time: '--:--', seconds: '--', date: '', full: '' }
  }
}

export function ClockWidget({ widget }: { widget: ClockWidgetData }) {
  const form = getWidgetForm(widget)
  const [now, setNow] = useState(() => new Date())

  const showSeconds = Boolean(widget.show_seconds)
  const use24h = widget.use_24h !== false

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>
    const schedule = () => {
      const delay = showSeconds ? 1000 - (Date.now() % 1000) : 60_000 - (Date.now() % 60_000)
      timer = setTimeout(() => {
        setNow(new Date())
        schedule()
      }, delay)
    }
    schedule()
    return () => clearTimeout(timer)
  }, [showSeconds])

  const parts = useMemo(
    () => formatParts(now, widget.timezone, use24h),
    [now, widget.timezone, use24h],
  )

  const timeSize = form.single ? (form.narrow ? 40 : 46) : form.roomy ? 82 : 62
  const colonBlink = !showSeconds

  return (
    <div
      className="widget-card h-full"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: form.single ? 2 : 8,
        padding: form.single ? '8px 14px' : form.roomy ? '16px 20px 14px' : '12px 16px',
        background: 'var(--surface-1)',
        border: '1px solid rgba(255,255,255,0.07)',
      }}
    >
      <Nameplate
        label={widgetTitle('clock', widget.label)}
        meta={widget.timezone ? widget.timezone.split('/').pop()?.replace(/_/g, ' ') : undefined}
        rule={form.roomy}
      />

      {form.single ? (
        <div className="flex-1 flex items-center justify-between" style={{ gap: S(10), minWidth: 0 }}>
          <TimeReadout parts={parts} size={timeSize} secondsSize={15} showSeconds={showSeconds} colonBlink={colonBlink} />
          {widget.show_date && parts.date && (
            <span
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: S(10),
                fontWeight: 500,
                letterSpacing: '0.08em',
                color: 'var(--text-tertiary)',
                textAlign: 'right',
                lineHeight: 1.35,
                minWidth: 0,
              }}
            >
              {parts.date}
            </span>
          )}
        </div>
      ) : (
        // Hora + data são UM bloco, centralizado: sem o nameplate genérico, um
        // relógio grande com a data colada no rodapé parecia inacabado.
        <div
          className="flex-1 flex flex-col justify-center"
          style={{ gap: S(4), minHeight: 0 }}
        >
          <TimeReadout
            parts={parts}
            size={timeSize}
            secondsSize={form.roomy ? 26 : 20}
            showSeconds={showSeconds}
            colonBlink={colonBlink}
          />
          {widget.show_date && parts.date && (
            <div
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: S(form.roomy ? 12 : 10.5),
                fontWeight: 500,
                letterSpacing: '0.08em',
                color: 'var(--text-tertiary)',
                flexShrink: 0,
              }}
            >
              {parts.date}
            </div>
          )}
          {form.roomy && parts.full && (
            <div
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: S(11),
                color: 'var(--text-tertiary)',
                flexShrink: 0,
              }}
            >
              {parts.full}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function TimeReadout({
  parts,
  size,
  secondsSize,
  showSeconds,
  colonBlink,
}: {
  parts: { time: string; seconds: string | null }
  size: number
  secondsSize: number
  showSeconds: boolean
  colonBlink: boolean
}) {
  const [hh, mm] = parts.time.split(/[:h]/)
  // P(): a hora acompanha a escala do perfil ativo — sem isto, o perfil de baixa
  // visão aumentava o texto de todos os widgets menos justamente o relógio.
  const mono: React.CSSProperties = {
    fontFamily: 'var(--font-mono)',
    fontWeight: 600,
    letterSpacing: '-0.04em',
    lineHeight: 0.95,
    fontFeatureSettings: '"tnum"',
    whiteSpace: 'nowrap',
  }

  return (
    <span className="instrument-readout" style={{ alignItems: 'baseline', gap: 1 }}>
      <span style={{ ...mono, fontSize: P(size), color: 'var(--text-primary)' }}>{hh}</span>
      <span
        className={colonBlink ? 'colon-blink' : undefined}
        style={{ ...mono, fontSize: P(size), color: 'var(--text-tertiary)', margin: '0 1px' }}
      >
        :
      </span>
      <span style={{ ...mono, fontSize: P(size), color: 'var(--text-primary)' }}>{mm}</span>
      {showSeconds && parts.seconds && (
        <span
          style={{
            ...mono,
            fontSize: P(secondsSize),
            fontWeight: 500,
            color: 'var(--accent)',
            letterSpacing: '0.02em',
            marginLeft: S(5),
          }}
        >
          {parts.seconds}
        </span>
      )}
    </span>
  )
}
