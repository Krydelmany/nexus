import { useEffect, useState } from 'react'
import type { TimerWidget as TimerWidgetData, ActionPayload } from 'shared-types'

/**
 * TimerWidget — Precision timepiece personality.
 * The ring glows and pulses when active. Tick marks around the ring
 * give it clock-face texture. The whole widget feels alive when running.
 */

// Escala de fontes/anel guiada pelo perfil ativo (acessibilidade nativa).
// O SVG escala via CSS mantendo o viewBox fixo — ticks/raio não mudam de geometria.
const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
export function TimerWidget({ widget, onAction }: { widget: TimerWidgetData, onAction: (a: ActionPayload) => void }) {
  const [displayed, setDisplayed] = useState(widget.remaining ?? 0)

  useEffect(() => {
    setDisplayed(widget.remaining ?? 0)
  }, [widget.remaining])

  useEffect(() => {
    if (!widget.running) return
    const id = setInterval(() => {
      setDisplayed(prev => Math.max(0, prev - 1))
    }, 1000)
    return () => clearInterval(id)
  }, [widget.running, widget.remaining])

  const R = 40
  const circumference = 2 * Math.PI * R
  const pct = widget.duration > 0 ? displayed / widget.duration : 0
  const offset = circumference * (1 - pct)
  const mins = Math.floor(displayed / 60)
  const secs = displayed % 60
  const isRunning = widget.running
  const orange = 'var(--timer-accent, var(--timer-orange))'

  // Generate tick marks around the ring (12 ticks, like a clock)
  const ticks = Array.from({ length: 12 }, (_, i) => {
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

  return (
    <div
      onClick={() => onAction({ command: 'timer.toggle', args: { widget_state: widget } })}
      className="widget-card touchable h-full border flex flex-col relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: isRunning
          ? `color-mix(in srgb, ${orange} 20%, transparent)`
          : 'rgba(255,255,255,0.07)',
        padding: '14px 16px',
        transition: 'border-color 400ms ease',
      }}
    >
      {/* Ambient glow line when running */}
      {isRunning && (
        <div
          className="ambient-glow"
          style={{
            position: 'absolute',
            top: 0, left: '20%', right: '20%',
            height: 1,
            background: `linear-gradient(90deg, transparent, ${orange}, transparent)`,
            borderRadius: 1,
          }}
        />
      )}

      {/* Header */}
      <div className="flex items-center gap-2">
        <span
          style={{
            color: 'var(--text-tertiary)',
            fontFamily: 'var(--font-sans)',
            fontSize: S(11),
            fontWeight: 500,
            flex: 1,
          }}
        >
          {widget.label || 'Timer'}
        </span>
        {/* Running indicator */}
        {isRunning && (
          <span
            className="indicator-breathe"
            style={{
              width: 5, height: 5,
              borderRadius: '50%',
              background: orange,
              boxShadow: `0 0 6px ${orange}`,
            }}
          />
        )}
      </div>

      {/* Ring + time */}
      <div className="flex-1 flex flex-col items-center justify-center gap-1.5">
        <div className="relative flex items-center justify-center" style={{ width: S(104), height: S(104) }}>
          <svg
            className={isRunning ? 'ring-pulse-active' : 'timer-ring'}
            viewBox="0 0 104 104"
            style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}
          >
            {/* Tick marks */}
            {ticks.map((t, i) => (
              <line
                key={i}
                x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2}
                stroke={isRunning ? orange : 'var(--surface-3)'}
                strokeWidth="1.2"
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
              strokeWidth="3"
              opacity="0.5"
            />

            {/* Progress — esmaecido quando parado (estado legível à distância) */}
            <circle
              className="timer-arc"
              cx="52" cy="52" r={R}
              fill="none"
              stroke={orange}
              strokeWidth="3.5"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={offset}
              transform="rotate(-90 52 52)"
              opacity={isRunning ? 1 : 0.35}
              style={{ transition: 'opacity 400ms ease' }}
            />
          </svg>

          {/* Time display — 26px é o máximo que cabe dentro do anel (R=40 →
              ~80px internos); parado = esmaecido, rodando = branco total */}
          <div className="relative flex flex-col items-center">
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: S(26),
                fontWeight: 600,
                color: isRunning ? 'var(--text-primary)' : 'var(--text-tertiary)',
                fontFeatureSettings: '"tnum"',
                letterSpacing: '-0.03em',
                lineHeight: 1,
                transition: 'color 400ms ease',
              }}
            >
              {String(mins).padStart(2, '0')}
              <span style={{ color: isRunning ? orange : 'var(--text-disabled)', opacity: 0.7 }}>:</span>
              {String(secs).padStart(2, '0')}
            </span>
          </div>
        </div>

        {/* Status chip */}
        <div
          style={{
            padding: '3px 10px',
            borderRadius: 6,
            background: isRunning
              ? `color-mix(in srgb, ${orange} 10%, transparent)`
              : 'rgba(255,255,255,0.03)',
            border: `1px solid ${isRunning ? `color-mix(in srgb, ${orange} 15%, transparent)` : 'rgba(255,255,255,0.04)'}`,
            transition: 'all 300ms ease',
          }}
        >
          <span
            style={{
              fontFamily: 'var(--font-sans)',
              fontSize: S(10),
              fontWeight: 600,
              letterSpacing: '0.1em',
              textTransform: 'uppercase',
              color: isRunning ? orange : 'var(--text-disabled)',
              transition: 'color 300ms ease',
            }}
          >
            {isRunning ? 'Em progresso' : 'Pausado'}
          </span>
        </div>
      </div>
    </div>
  )
}
