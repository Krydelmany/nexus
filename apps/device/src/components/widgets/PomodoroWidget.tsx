import { useEffect, useState } from 'react'
import type { PomodoroWidget as PomodoroData, ActionPayload, PomodoroPhase } from 'shared-types'

/**
 * PomodoroWidget — Técnica Pomodoro completa.
 *
 * Fases: FOCO → PAUSA CURTA → [N vezes] → PAUSA LONGA → recomeça
 * Controles: Pular fase | Iniciar/Pausar | Reiniciar fase
 * Toque no card: inicia/pausa (igual ao TimerWidget)
 */

// ── Cores por fase ────────────────────────────────────────────────────────

const PHASE_COLOR: Record<PomodoroPhase, string> = {
  focus:       'var(--timer-orange)',
  short_break: 'var(--success)',
  long_break:  'var(--stat-cyan)',
}

const PHASE_LABEL: Record<PomodoroPhase, string> = {
  focus:       'FOCO',
  short_break: 'PAUSA CURTA',
  long_break:  'PAUSA LONGA',
}

// ── Helpers ──────────────────────────────────────────────────────────────

function fmt(seconds: number): string {
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

// Escala de fontes/alvos guiada pelo perfil ativo (acessibilidade nativa).
// O anel SVG escala via CSS (width/height em calc) mantendo o viewBox fixo —
// a geometria interna (R, cx, cy) não muda.
const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`

function phaseDuration(widget: PomodoroData): number {
  if (widget.phase === 'focus') return widget.work_duration
  if (widget.phase === 'short_break') return widget.short_break_duration
  return widget.long_break_duration
}

// ── Componente principal ──────────────────────────────────────────────────

export function PomodoroWidget({
  widget,
  onAction,
  compactForScale = false,
}: {
  widget: PomodoroData
  onAction: (a: ActionPayload) => void
  compactForScale?: boolean
}) {
  const serverRemaining = widget.remaining ?? 0
  const [clock, setClock] = useState({ source: serverRemaining, displayed: serverRemaining })
  if (clock.source !== serverRemaining) {
    setClock({ source: serverRemaining, displayed: serverRemaining })
  }
  const displayed = clock.displayed

  // Interpolação local entre ticks do servidor (igual ao TimerWidget)
  useEffect(() => {
    if (!widget.running) return
    const id = setInterval(() => {
      setClock(prev => ({ ...prev, displayed: Math.max(0, prev.displayed - 1) }))
    }, 1000)
    return () => clearInterval(id)
  }, [widget.running, widget.remaining])

  const color = PHASE_COLOR[widget.phase] ?? 'var(--timer-orange)'
  const isRunning = widget.running
  const total = phaseDuration(widget)
  const pct = total > 0 ? displayed / total : 0

  const R = 52
  const circumference = 2 * Math.PI * R
  const offset = circumference * (1 - pct)

  const toggle = () => onAction({ command: 'pomodoro.toggle', args: { widget_state: widget } })
  const skip   = (e: React.MouseEvent) => { e.stopPropagation(); onAction({ command: 'pomodoro.skip',   args: { widget_state: widget } }) }
  const reset  = (e: React.MouseEvent) => { e.stopPropagation(); onAction({ command: 'pomodoro.reset',  args: { widget_state: widget } }) }

  return (
    <div
      onClick={toggle}
      className="widget-card touchable h-full border flex flex-col relative overflow-hidden"
      data-layout={compactForScale ? 'scaled-compact' : 'standard'}
      style={{
        background: 'var(--surface-1)',
        borderColor: isRunning
          ? `color-mix(in srgb, ${color} 25%, transparent)`
          : 'rgba(255,255,255,0.07)',
        transition: 'border-color 400ms ease',
      }}
    >
      {/* Top glow */}
      {isRunning && (
        <div
          className="ambient-glow"
          style={{
            position: 'absolute',
            top: 0, left: '15%', right: '15%',
            height: 1,
            background: `linear-gradient(90deg, transparent, ${color}, transparent)`,
          }}
        />
      )}

      {/* ── Header ── */}
      <div
        className="flex items-center justify-between"
        style={{ padding: compactForScale ? '8px 12px 0' : '10px 14px 0' }}
      >
        {/* Label */}
        <span style={{
          fontFamily: 'var(--font-sans)', fontSize: S(11), fontWeight: 500,
          color: 'var(--text-tertiary)',
        }}>
          {widget.label || 'Pomodoro'}
        </span>

        {/* Dots de sessão */}
        {compactForScale ? (
          <span style={{
            fontFamily: 'var(--font-mono)',
            fontSize: S(10),
            fontWeight: 600,
            color: 'var(--text-secondary)',
          }}>
            Sessão {Math.min(widget.sessions_completed + 1, widget.total_sessions)}/{widget.total_sessions}
          </span>
        ) : (
          <SessionDots
            completed={widget.sessions_completed}
            total={widget.total_sessions}
            color={color}
            phase={widget.phase}
          />
        )}
      </div>

      {/* ── Abas de fase ── */}
      {!compactForScale && <PhaseTabs phase={widget.phase} />}

      {/* ── Ring + tempo ── */}
      {/* Anel de 96px: orçamento da célula 'large' de 210px (header 26 + abas 26 +
          anel 96 + controles 58) — o anel de 136px dependia das linhas auto-expansíveis */}
      <div className="flex-1 flex flex-col items-center justify-center" style={{ padding: compactForScale ? '0 12px' : '0 16px' }}>
        <div
          className="relative flex items-center justify-center"
          style={{ width: S(compactForScale ? 86 : 96), height: S(compactForScale ? 86 : 96) }}
        >
          <svg
            className={isRunning ? 'ring-pulse-active' : 'timer-ring'}
            viewBox="0 0 136 136"
            style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}
          >
            {/* Track — strokes compensam a redução do SVG (viewBox 136 → 96px) */}
            <circle cx="68" cy="68" r={R} fill="none" stroke="var(--surface-3)" strokeWidth="5.5" opacity="0.4" />
            {/* Progresso — glow só quando rodando (motion = informação);
                esmaecido quando parado (estado legível à distância) */}
            <circle
              className="timer-arc"
              cx="68" cy="68" r={R}
              fill="none"
              stroke={color}
              strokeWidth="6"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={offset}
              transform="rotate(-90 68 68)"
              opacity={isRunning ? 1 : 0.35}
              style={{
                filter: isRunning ? `drop-shadow(0 0 4px ${color})` : 'none',
                transition: 'opacity 400ms ease',
              }}
            />
          </svg>

          {/* Tempo — 22px é o teto dentro do anel de 96px (~73px internos) */}
          <div className="relative flex flex-col items-center gap-0.5">
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: P(22),
                fontWeight: 600,
                color: isRunning ? 'var(--text-primary)' : 'var(--text-tertiary)',
                fontFeatureSettings: '"tnum"',
                letterSpacing: '-0.03em',
                lineHeight: 1,
                transition: 'color 400ms ease',
              }}
            >
              {fmt(displayed).slice(0, 2)}
              <span style={{ color: isRunning ? color : 'var(--text-disabled)', opacity: 0.7 }}>:</span>
              {fmt(displayed).slice(3)}
            </span>
            <span style={{
              fontFamily: 'var(--font-sans)',
              fontSize: S(compactForScale ? 10 : 8),
              fontWeight: 600,
              letterSpacing: '0.1em',
              color: isRunning ? color : 'var(--text-disabled)',
              textTransform: 'uppercase',
              transition: 'color 300ms ease',
            }}>
              {PHASE_LABEL[widget.phase]}
            </span>
          </div>
        </div>
      </div>

      {/* ── Controles ── */}
      <div
        className="flex items-center justify-center"
        style={{
          gap: compactForScale ? 10 : 12,
          padding: compactForScale ? '2px 12px 8px' : '4px 16px 10px',
        }}
        onClick={e => e.stopPropagation()}
      >
        {/* Pular fase */}
        <ControlButton onClick={skip} title="Pular fase" compact={compactForScale}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <polygon points="5 4 15 12 5 20" />
            <line x1="19" y1="5" x2="19" y2="19" />
          </svg>
        </ControlButton>

        {/* Iniciar / Pausar */}
        <button
          onClick={toggle}
          className="touchable"
          aria-label={isRunning ? 'Pausar Pomodoro' : 'Iniciar Pomodoro'}
          style={{
            width: S(compactForScale ? 40 : 44), height: S(compactForScale ? 40 : 44),
            borderRadius: '50%',
            background: isRunning
              ? `color-mix(in srgb, ${color} 18%, transparent)`
              : `color-mix(in srgb, ${color} 12%, transparent)`,
            border: `1.5px solid color-mix(in srgb, ${color} 35%, transparent)`,
            color: color,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}
        >
          {isRunning ? (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
              <rect x="6" y="4" width="4" height="16" rx="1.5"/>
              <rect x="14" y="4" width="4" height="16" rx="1.5"/>
            </svg>
          ) : (
            <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
              <polygon points="8 4 20 12 8 20" />
            </svg>
          )}
        </button>

        {/* Reiniciar fase */}
        <ControlButton onClick={reset} title="Reiniciar fase" compact={compactForScale}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
            <path d="M3 3v5h5" />
          </svg>
        </ControlButton>
      </div>
    </div>
  )
}

// ── Sub-componentes ───────────────────────────────────────────────────────

function PhaseTabs({ phase }: { phase: PomodoroPhase }) {
  const tabs: { key: PomodoroPhase; label: string }[] = [
    { key: 'focus',       label: 'Foco' },
    { key: 'short_break', label: 'Pausa' },
    { key: 'long_break',  label: 'Pausa Longa' },
  ]
  return (
    <div
      className="flex items-center gap-1"
      style={{ padding: '6px 14px 0', flexShrink: 0 }}
    >
      {tabs.map(t => {
        const active = t.key === phase
        const color = PHASE_COLOR[t.key]
        return (
          <div
            key={t.key}
            style={{
              padding: '3px 8px',
              borderRadius: 6,
              background: active ? `color-mix(in srgb, ${color} 15%, transparent)` : 'transparent',
              border: `1px solid ${active ? `color-mix(in srgb, ${color} 30%, transparent)` : 'transparent'}`,
              transition: 'all 300ms ease',
            }}
          >
            <span style={{
              fontFamily: 'var(--font-sans)',
              fontSize: S(9),
              fontWeight: 600,
              letterSpacing: '0.07em',
              textTransform: 'uppercase',
              color: active ? color : 'var(--text-disabled)',
              transition: 'color 300ms ease',
            }}>
              {t.label}
            </span>
          </div>
        )
      })}
    </div>
  )
}

function SessionDots({
  completed, total, color, phase,
}: {
  completed: number
  total: number
  color: string
  phase: PomodoroPhase
}) {
  // Mostra no máximo 8 dots para não transbordar
  const cap = Math.min(total, 8)
  return (
    <div className="flex items-center gap-1">
      {Array.from({ length: cap }, (_, i) => {
        // dot preenchido = sessão concluída; dot atual (em foco) = meio preenchido
        const done = i < completed
        const current = i === completed && phase === 'focus'
        return (
          <div
            key={i}
            style={{
              width: 5, height: 5,
              borderRadius: '50%',
              background: done
                ? color
                : current
                  ? `color-mix(in srgb, ${color} 40%, transparent)`
                  : 'var(--surface-3)',
              border: `1px solid ${done || current ? color : 'transparent'}`,
              transition: 'all 300ms ease',
              flexShrink: 0,
            }}
          />
        )
      })}
    </div>
  )
}

function ControlButton({
  onClick, title, children, compact = false,
}: {
  onClick: (e: React.MouseEvent) => void
  title: string
  children: React.ReactNode
  compact?: boolean
}) {
  return (
    <button
      onClick={onClick}
      title={title}
      aria-label={title}
      className="touchable"
      style={{
        width: S(compact ? 28 : 30), height: S(compact ? 28 : 30),
        borderRadius: 10,
        background: 'var(--surface-2)',
        border: '1px solid var(--border)',
        color: 'var(--text-tertiary)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}
    >
      {children}
    </button>
  )
}
