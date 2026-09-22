import { useEffect, useState } from 'react'
import type { TimerWidget as TimerWidgetData, ActionPayload } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { CalibrationRail, LiveDot, Nameplate } from './InstrumentParts'
import { S, P, getWidgetForm } from './widgetForm'
import { getTimerTapAction } from './timerWidgetLogic'

/**
 * TimerWidget — cronômetro de precisão.
 *
 * Gramática: card neutro com borda hairline SEMPRE — o estado vive no conteúdo
 * (arco colorido, dot respirando, tag de modo). O anel esvazia pela DIREITA
 * (espelhado — sentido anti-horário a partir do topo).
 *
 * Responsivo nos 12 presets: 1 linha vira leitura horizontal + trilho calibrado
 * (sem anel espremido); 2 linhas mantém anel + tempo ao lado; 3–4 linhas colocam
 * o tempo DENTRO do anel e usam a altura extra para total/decorrido.
 */

const R = 40
const CIRCUMFERENCE = 2 * Math.PI * R

// Tick marks ao redor do anel (12, como um relógio) — geometria fixa do viewBox 104
const TICKS = Array.from({ length: 12 }, (_, i) => {
  const angle = (i * 30 - 90) * (Math.PI / 180)
  const outerR = R + 7
  const innerR = R + 3
  return {
    x1: 52 + Math.cos(angle) * innerR,
    y1: 52 + Math.sin(angle) * innerR,
    x2: 52 + Math.cos(angle) * outerR,
    y2: 52 + Math.sin(angle) * outerR,
  }
})

function TimerRing({ size, pct, isRunning, accent, strokeScale, children }: {
  size: number
  pct: number
  isRunning: boolean
  accent: string
  strokeScale: number
  children?: React.ReactNode
}) {
  const offset = CIRCUMFERENCE * (1 - pct)
  return (
    <div className="relative flex items-center justify-center" style={{ width: S(size), height: S(size), flexShrink: 0 }}>
      <svg
        className={isRunning ? 'ring-pulse-active' : undefined}
        viewBox="0 0 104 104"
        style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', color: accent }}
      >
        {TICKS.map((t, i) => (
          <line
            key={i}
            x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2}
            stroke={isRunning ? accent : 'var(--surface-3)'}
            strokeWidth={1.2 * strokeScale}
            strokeLinecap="round"
            opacity={i % 3 === 0 ? 0.6 : 0.25}
            style={{ transition: 'stroke 300ms ease' }}
          />
        ))}

        {/* Track */}
        <circle
          cx="52" cy="52" r={R}
          fill="none"
          stroke="var(--surface-3)"
          strokeWidth={3 * strokeScale}
          opacity="0.5"
        />

        {/* Progresso — espelhado (translate+scale inverte sobre x=52): o arco
            recua pela DIREITA do topo ao esvaziar, não pela esquerda.
            Esmaecido quando parado (estado legível à distância). */}
        <circle
          className="timer-arc"
          cx="52" cy="52" r={R}
          fill="none"
          stroke={accent}
          strokeWidth={3.5 * strokeScale}
          strokeLinecap="round"
          strokeDasharray={CIRCUMFERENCE}
          strokeDashoffset={offset}
          transform="translate(104 0) scale(-1 1) rotate(-90 52 52)"
          opacity={isRunning ? 1 : 0.35}
          style={{ transition: 'opacity 400ms ease' }}
        />
      </svg>
      {children && (
        <div className="relative flex flex-col items-center" style={{ gap: 2 }}>
          {children}
        </div>
      )}
    </div>
  )
}

export function TimerWidget({ widget, onAction }: { widget: TimerWidgetData, onAction: (a: ActionPayload) => void }) {
  const serverRemaining = widget.remaining ?? 0
  const [clock, setClock] = useState({ source: serverRemaining, displayed: serverRemaining })
  if (clock.source !== serverRemaining) {
    setClock({ source: serverRemaining, displayed: serverRemaining })
  }
  const displayed = clock.displayed

  useEffect(() => {
    if (!widget.running) return
    const id = setInterval(() => {
      setClock(prev => ({ ...prev, displayed: Math.max(0, prev.displayed - 1) }))
    }, 1000)
    return () => clearInterval(id)
  }, [widget.running, widget.remaining])

  const form = getWidgetForm(widget)
  const pct = widget.duration > 0 ? displayed / widget.duration : 0
  const mins = Math.floor(displayed / 60)
  const secs = displayed % 60
  const isRunning = widget.running
  const isFinished = displayed <= 0 && !isRunning
  const accent = 'var(--timer-accent, var(--timer-orange))'

  const elapsed = Math.max(0, (widget.duration ?? 0) - displayed)
  const elapsedText = `${String(Math.floor(elapsed / 60)).padStart(2, '0')}:${String(elapsed % 60).padStart(2, '0')}`
  const totalText = `${String(Math.floor((widget.duration ?? 0) / 60)).padStart(2, '0')}:${String((widget.duration ?? 0) % 60).padStart(2, '0')}`
  const status = isFinished ? 'Finalizado · toque para reiniciar' : isRunning ? 'Em progresso' : 'Pausado'
  const modeTag = widget.mode === 'alarm' ? 'Alarme' : 'Contagem'

  // Anel: some no preset de 1 linha (vira trilho); cresce com a altura disponível.
  const ringSize = form.stage ? 208 : form.roomy ? (form.wide ? 150 : 124) : form.wide ? 118 : 104
  const strokeScale = 104 / ringSize
  const timeInside = form.roomy || form.stage

  const timeNode = (
    <span
      style={{
        fontFamily: 'var(--font-mono)',
        fontSize: P(timeInside ? (form.stage ? 52 : 30) : form.single ? (form.narrow ? 32 : 36) : form.wide ? 52 : 44),
        fontWeight: 600,
        color: isRunning ? 'var(--text-primary)' : 'var(--text-tertiary)',
        fontFeatureSettings: '"tnum"',
        letterSpacing: '-0.03em',
        lineHeight: 1,
        transition: 'color 400ms ease',
        whiteSpace: 'nowrap',
      }}
    >
      {String(mins).padStart(2, '0')}
      <span style={{ color: isRunning ? accent : 'var(--text-disabled)', opacity: 0.7 }}>:</span>
      {String(secs).padStart(2, '0')}
    </span>
  )

  return (
    <div
      onClick={() => onAction(getTimerTapAction(widget))}
      className="widget-card touchable h-full border flex relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        padding: form.single ? '10px 14px' : form.roomy ? '16px 20px' : '14px 18px',
        flexDirection: 'column',
        gap: form.single ? 6 : 10,
        overflow: 'hidden',
      }}
    >
      <Nameplate
        label={widgetTitle('timer', widget.label)}
        meta={
          <>
            {isRunning && <LiveDot color={accent} />}
            <span style={{ color: isRunning ? accent : 'var(--text-tertiary)' }}>{modeTag}</span>
          </>
        }
      />

      {form.single ? (
        // 1 linha: leitura horizontal + trilho calibrado (sem anel espremido)
        <>
          <div className="flex-1 flex items-center justify-between" style={{ minWidth: 0, gap: 8 }}>
            {timeNode}
            <span
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: S(10),
                fontWeight: 600,
                letterSpacing: '0.1em',
                textTransform: 'uppercase',
                color: isRunning ? accent : 'var(--text-disabled)',
                textAlign: 'right',
                transition: 'color 300ms ease',
              }}
            >
              {isFinished ? 'Finalizado' : isRunning ? 'Rodando' : 'Pausado'}
            </span>
          </div>
          <CalibrationRail value={pct * 100} accent={accent} height={5} divisions={12} majorEvery={3} />
        </>
      ) : timeInside ? (
        // 3–4 linhas: tempo DENTRO do anel (peça central) + dados de apoio
        <>
          <div className="flex-1 flex items-center justify-center" style={{ minHeight: 0 }}>
            <TimerRing size={ringSize} pct={pct} isRunning={isRunning} accent={accent} strokeScale={strokeScale}>
              {timeNode}
              <span
                style={{
                  fontFamily: 'var(--font-sans)',
                  fontSize: S(9),
                  fontWeight: 600,
                  letterSpacing: '0.14em',
                  textTransform: 'uppercase',
                  color: isRunning ? accent : 'var(--text-disabled)',
                  transition: 'color 300ms ease',
                }}
              >
                {isFinished ? 'Finalizado' : isRunning ? 'Rodando' : 'Pausado'}
              </span>
            </TimerRing>
          </div>
          <div className="flex items-center justify-between" style={{ flexShrink: 0 }}>
            <span className="instrument-meta" style={{ color: 'var(--text-disabled)' }}>
              {`Total ${totalText}`}
            </span>
            <span className="instrument-meta" style={{ color: 'var(--text-tertiary)' }}>
              {`Decorrido ${elapsedText}`}
            </span>
          </div>
        </>
      ) : (
        // 2 linhas: anel + tempo ao lado + status
        <div className="flex-1 flex items-center" style={{ gap: S(18), minHeight: 0 }}>
          <TimerRing size={ringSize} pct={pct} isRunning={isRunning} accent={accent} strokeScale={strokeScale} />
          <div className="flex flex-col justify-center" style={{ minWidth: 0, gap: 5 }}>
            {timeNode}
            <span
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: S(10),
                fontWeight: 600,
                letterSpacing: '0.1em',
                textTransform: 'uppercase',
                color: isRunning ? accent : 'var(--text-disabled)',
                transition: 'color 300ms ease',
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
              }}
            >
              {status}
            </span>
          </div>
        </div>
      )}
    </div>
  )
}
