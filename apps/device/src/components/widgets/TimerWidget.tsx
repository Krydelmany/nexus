import { useEffect, useState } from 'react'
import type { TimerWidget as TimerWidgetData, ActionPayload, WidgetSize } from 'shared-types'
import { DEFAULT_WIDGET_SIZE } from 'shared-types'
import { getTimerTapAction } from './timerWidgetLogic'

/**
 * TimerWidget — Precision timepiece personality.
 *
 * Gramática visual padronizada com os demais widgets (clima/mídia): card neutro
 * com borda hairline SEMPRE — o estado "rodando" vive no conteúdo (anel colorido,
 * dot respirando, status), nunca na moldura. O anel esvazia pela DIREITA
 * (espelhado — sentido anti-horário a partir do topo).
 *
 * Variantes: large/screen (padrão 2×2 — anel 120 + tempo gigante) e compacta
 * (small/medium/tall — anel 64 + tempo 26).
 */

// Escala de fontes/anel guiada pelo perfil ativo (acessibilidade nativa).
// O SVG escala via CSS mantendo o viewBox fixo — ticks/raio não mudam de geometria.
const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`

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

function TimerRing({ size, pct, isRunning, orange, strokeScale }: {
  size: number
  pct: number
  isRunning: boolean
  orange: string
  strokeScale: number
}) {
  const offset = CIRCUMFERENCE * (1 - pct)
  return (
    <div className="relative flex items-center justify-center" style={{ width: S(size), height: S(size), flexShrink: 0 }}>
      <svg
        className={isRunning ? 'ring-pulse-active' : 'timer-ring'}
        viewBox="0 0 104 104"
        style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}
      >
        {TICKS.map((t, i) => (
          <line
            key={i}
            x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2}
            stroke={isRunning ? orange : 'var(--surface-3)'}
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
          stroke={orange}
          strokeWidth={3.5 * strokeScale}
          strokeLinecap="round"
          strokeDasharray={CIRCUMFERENCE}
          strokeDashoffset={offset}
          transform="translate(104 0) scale(-1 1) rotate(-90 52 52)"
          opacity={isRunning ? 1 : 0.35}
          style={{ transition: 'opacity 400ms ease' }}
        />
      </svg>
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

  const pct = widget.duration > 0 ? displayed / widget.duration : 0
  const mins = Math.floor(displayed / 60)
  const secs = displayed % 60
  const isRunning = widget.running
  const isFinished = displayed <= 0 && !isRunning
  const orange = 'var(--timer-accent, var(--timer-orange))'

  const size = (widget.size ?? DEFAULT_WIDGET_SIZE.timer) as WidgetSize
  const isLarge = size === 'large' || size === 'screen'

  // Anel: 120px no large (2×2 = 210px de célula), 64px no compacto (célula de 100px).
  // strokeScale compensa a redução do viewBox 104 para o px final.
  const ringSize = isLarge ? 120 : 64
  const strokeScale = 104 / ringSize

  return (
    <div
      onClick={() => onAction(getTimerTapAction(widget))}
      className="widget-card touchable h-full border flex items-center relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        padding: isLarge ? '16px 20px' : '10px 14px',
        gap: S(isLarge ? 20 : 12),
        overflow: 'hidden',
      }}
    >
      <TimerRing size={ringSize} pct={pct} isRunning={isRunning} orange={orange} strokeScale={strokeScale} />

      {/* Label + tempo gigante + status */}
      <div className="flex flex-col justify-center" style={{ minWidth: 0, gap: isLarge ? 6 : 2 }}>
        <div className="flex items-center gap-2" style={{ minWidth: 0 }}>
          <span
            style={{
              color: 'var(--text-tertiary)',
              fontFamily: 'var(--font-sans)',
              fontSize: S(isLarge ? 13 : 11),
              fontWeight: 500,
              letterSpacing: '0.02em',
              minWidth: 0,
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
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
                flexShrink: 0,
              }}
            />
          )}
        </div>

        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: P(isLarge ? 48 : 26),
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

        <span
          style={{
            fontFamily: 'var(--font-sans)',
            fontSize: S(isLarge ? 10 : 9),
            fontWeight: 600,
            letterSpacing: '0.1em',
            textTransform: 'uppercase',
            color: isRunning ? orange : 'var(--text-disabled)',
            transition: 'color 300ms ease',
          }}
        >
          {isFinished ? 'Finalizado · toque para reiniciar' : isRunning ? 'Em progresso' : 'Pausado'}
        </span>
      </div>
    </div>
  )
}
