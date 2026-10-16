import { useEffect, useRef, useState } from 'react'
import type { ActionPayload, StopwatchWidget as StopwatchWidgetData } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { CalibrationRail, Nameplate, Readout } from './InstrumentParts'
import { S, getWidgetForm } from './widgetForm'

/**
 * StopwatchWidget — cronômetro crescente com voltas.
 *
 * O backend é a fonte de verdade (elapsed_cs += 100 por tick), mas o device
 * interpola localmente a cada 50ms enquanto running=true para o display não
 * "pular" de segundo em segundo. Toda ação reenvia o widget_state com o tempo
 * interpolado — evita o cronômetro andar para trás depois de pausar.
 */

function formatCs(totalCs: number): { main: string; cs: string } {
  const safe = Math.max(0, Math.floor(totalCs))
  const cs = safe % 100
  const totalSeconds = Math.floor(safe / 100)
  const h = Math.floor(totalSeconds / 3600)
  const m = Math.floor((totalSeconds % 3600) / 60)
  const s = totalSeconds % 60
  const pad = (v: number) => String(v).padStart(2, '0')
  const main = h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`
  return { main, cs: pad(cs) }
}

export function StopwatchWidget({
  widget,
  onAction,
}: {
  widget: StopwatchWidgetData
  onAction: (a: ActionPayload) => void
}) {
  const form = getWidgetForm(widget)
  const serverElapsed = widget.elapsed_cs ?? 0
  const [displayCs, setDisplayCs] = useState(serverElapsed)
  const baseRef = useRef({ cs: serverElapsed, at: Date.now() })

  useEffect(() => {
    baseRef.current = { cs: serverElapsed, at: Date.now() }
    setDisplayCs(serverElapsed)
  }, [serverElapsed])

  useEffect(() => {
    if (!widget.running) return
    const id = setInterval(() => {
      const { cs, at } = baseRef.current
      setDisplayCs(cs + (Date.now() - at) / 10)
    }, 50)
    return () => clearInterval(id)
  }, [widget.running])

  const stateForAction = (): StopwatchWidgetData => ({
    ...widget,
    elapsed_cs: Math.floor(displayCs),
  })
  const send = (command: string) =>
    onAction({ command, args: { widget_state: stateForAction() } })

  const { main, cs } = formatCs(displayCs)
  const laps = widget.laps ?? []
  const lastLap = laps[laps.length - 1]

  const button = (
    key: string,
    label: string,
    command: string,
    primary = false,
  ) => (
    <button
      key={key}
      type="button"
      className="touchable"
      aria-label={label}
      onClick={() => send(command)}
      style={{
        flex: 1,
        minHeight: S(form.single ? 30 : 40),
        borderRadius: 12,
        border: primary ? 'none' : '1px solid var(--border)',
        background: primary
          ? widget.running ? 'var(--timer-orange)' : 'var(--accent)'
          : 'var(--surface-2)',
        color: primary ? 'var(--on-accent, #0c0c0e)' : 'var(--text-secondary)',
        fontFamily: 'var(--font-sans)',
        fontWeight: 700,
        fontSize: S(form.single ? 11 : 12.5),
        letterSpacing: '0.02em',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: S(6),
        padding: `0 ${S(8)}`,
        boxShadow: primary
          ? `0 4px 16px color-mix(in srgb, ${widget.running ? 'var(--timer-orange)' : 'var(--accent)'} 26%, transparent)`
          : 'none',
      }}
    >
      {label}
    </button>
  )

  return (
    <div
      className="widget-card h-full"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: form.single ? 4 : 8,
        padding: form.single ? '8px 12px' : form.roomy ? '16px 18px 14px' : 14,
        background: 'var(--surface-1)',
        border: '1px solid rgba(255,255,255,0.07)',
      }}
    >
      <Nameplate
        label={widgetTitle('stopwatch', widget.label)}
        meta={widget.running ? 'Rodando' : 'Pausado'}
        metaColor={widget.running ? 'var(--timer-orange)' : 'var(--text-tertiary)'}
        rule={form.roomy}
      />

      <div className="flex-1 flex items-end" style={{ gap: S(10), minWidth: 0 }}>
        <Readout
          value={main}
          valueSize={form.single ? (form.narrow ? 30 : 36) : form.roomy ? 64 : 46}
          scale="primary"
          title={main}
        />
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: S(form.single ? 13 : form.roomy ? 22 : 17),
            fontWeight: 500,
            color: 'var(--text-tertiary)',
            fontFeatureSettings: '"tnum"',
            paddingBottom: S(2),
          }}
        >
          .{cs}
        </span>
      </div>

      {form.roomy && (
        <div style={{ flexShrink: 0 }}>
          <CalibrationRail
            value={serverElapsed > 0 ? Math.min(100, (serverElapsed / 6000) * 100) : 0}
            accent="var(--accent)"
            height={5}
            divisions={30}
            majorEvery={5}
            cursor={false}
          />
        </div>
      )}

      {/* Última volta SEMPRE visível (≥ medium): no 'large' — tamanho padrão do
          widget — a volta era salva mas não aparecia em lugar nenhum, e o toque
          parecia morto. key={laps.length} reanima o flash a cada nova volta. */}
      {!form.single && lastLap && (
        <div
          key={laps.length}
          className="flex items-center justify-between"
          style={{
            flexShrink: 0,
            fontFamily: 'var(--font-mono)',
            fontSize: S(8.5),
            color: 'var(--text-disabled)',
            letterSpacing: '0.06em',
            animation: 'lapFlash 520ms var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)) both',
          }}
        >
          <span>ÚLTIMA VOLTA {formatCs(lastLap.total_cs).main}</span>
          <span>{laps.length} {laps.length === 1 ? 'VOLTA' : 'VOLTAS'}</span>
        </div>
      )}

      {form.roomy && laps.length > 0 && (
        <div
          className="nexus-scroll"
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: 2,
            overflow: 'hidden',
            flexShrink: 0,
          }}
        >
          {laps.slice(-3).reverse().map(lap => {
            const { main: lapMain, cs: lapCs } = formatCs(lap.total_cs)
            const delta = lap.index > 1 ? lap.total_cs - (laps[lap.index - 2]?.total_cs ?? 0) : lap.total_cs
            const { main: dMain, cs: dCs } = formatCs(delta)
            return (
              <div
                key={lap.index}
                className="flex items-center justify-between"
                style={{ fontFamily: 'var(--font-mono)', fontSize: S(10), color: 'var(--text-tertiary)' }}
              >
                <span>#{String(lap.index).padStart(2, '0')}</span>
                <span style={{ color: 'var(--text-disabled)' }}>+{dMain}.{dCs}</span>
                <span style={{ color: 'var(--text-primary)', fontFeatureSettings: '"tnum"' }}>{lapMain}.{lapCs}</span>
              </div>
            )
          })}
        </div>
      )}

      <div className="flex" style={{ gap: S(8), flexShrink: 0 }}>
        {button('toggle', widget.running ? 'Pausar' : displayCs > 0 ? 'Continuar' : 'Iniciar', 'stopwatch.toggle', true)}
        {!form.single && button('lap', 'Volta', 'stopwatch.lap')}
        {!form.single && button('reset', 'Zerar', 'stopwatch.reset')}
      </div>
    </div>
  )
}
