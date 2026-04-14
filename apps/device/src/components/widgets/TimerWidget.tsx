import { useEffect, useState } from 'react'
import type { TimerWidget as TimerWidgetData, ActionPayload } from 'shared-types'

/**
 * TimerWidget — Precision timepiece personality.
 * The ring glows and pulses when active. Tick marks around the ring
 * give it clock-face texture. The whole widget feels alive when running.
 */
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
      y1: 52 + Math.sin(angle) * outerR,
      x2: 52 + Math.cos(angle) * outerR,
      y2: 52 + Math.sin(angle) * outerR,
    }
  })

  return (
    <div
      onClick={() => onAction({ command: 'timer.toggle', args: { widget_state: widget } })}
      className="widget-card h-full rounded-[16px] border flex flex-col cursor-pointer relative"
      style={{
        background: `
          linear-gradient(170deg,
            color-mix(in srgb, ${orange} ${isRunning ? 5 : 2}%, transparent) 0%,
            var(--surface-1) 35%,
            rgba(17, 17, 19, 0.97) 100%
          )
        `,
        borderColor: isRunning
          ? `color-mix(in srgb, ${orange} 20%, transparent)`
          : 'rgba(255,255,255,0.06)',
        padding: '14px 16px',
        transition: 'border-color 400ms ease, background 400ms ease',
        WebkitTapHighlightColor: 'transparent',
        userSelect: 'none',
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
        <svg
          width="13" height="13" viewBox="0 0 24 24"
          fill="none" stroke={orange} strokeWidth="2.2"
          strokeLinecap="round" strokeLinejoin="round"
          style={{ flexShrink: 0 }}
        >
          <circle cx="12" cy="13" r="8" />
          <polyline points="12 9 12 13 14.5 15" />
          <line x1="10" y1="2" x2="14" y2="2" />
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
        <div className="relative flex items-center justify-center" style={{ width: 104, height: 104 }}>
          <svg
            className={isRunning ? 'ring-pulse-active' : 'timer-ring'}
            width="104" height="104"
            viewBox="0 0 104 104"
            style={{ position: 'absolute', inset: 0 }}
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

            {/* Progress */}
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
            />
          </svg>

          {/* Time display */}
          <div className="relative flex flex-col items-center">
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: 22,
                fontWeight: 600,
                color: 'var(--text-primary)',
                fontFeatureSettings: '"tnum"',
                letterSpacing: '-0.02em',
                lineHeight: 1,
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
              fontSize: 10,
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
