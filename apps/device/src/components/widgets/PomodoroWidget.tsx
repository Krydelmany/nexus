import { useEffect, useState } from 'react'
import type { PomodoroWidget as PomodoroData, ActionPayload, PomodoroPhase } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { CalibrationRail, LiveDot, Nameplate } from './InstrumentParts'
import { S, P, getWidgetForm } from './widgetForm'

/**
 * PomodoroWidget — relógio de ciclos.
 *
 * Fases: FOCO → PAUSA CURTA → [N vezes] → PAUSA LONGA → recomeça
 * Controles: Pular fase | Iniciar/Pausar | Reiniciar fase
 * Toque no card: inicia/pausa (igual ao TimerWidget)
 *
 * Responsivo: 1 linha (ou perfil ampliado) vira régua horizontal — tempo, fase e
 * controles sem anel; 2 linhas mantém anel + abas; 3–4 linhas colocam o tempo
 * dentro do anel e mostram a previsão da próxima fase + progresso do ciclo.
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

function phaseDuration(widget: PomodoroData): number {
  if (widget.phase === 'focus') return widget.work_duration
  if (widget.phase === 'short_break') return widget.short_break_duration
  return widget.long_break_duration
}

function nextPhaseInfo(widget: PomodoroData): { label: string; duration: number } {
  if (widget.phase !== 'focus') return { label: 'Foco', duration: widget.work_duration }
  const nextIsLong = widget.sessions_completed + 1 >= widget.total_sessions
  return nextIsLong
    ? { label: 'Pausa longa', duration: widget.long_break_duration }
    : { label: 'Pausa curta', duration: widget.short_break_duration }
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

  const form = getWidgetForm(widget)
  const compact = compactForScale || form.single
  const color = PHASE_COLOR[widget.phase] ?? 'var(--timer-orange)'
  const isRunning = widget.running
  const total = phaseDuration(widget)
  const pct = total > 0 ? displayed / total : 0

  const R = 52
  const circumference = 2 * Math.PI * R
  const offset = circumference * (1 - pct)
  const ringSize = form.stage ? 190 : form.roomy ? 148 : 96
  const cycleDone = widget.sessions_completed + (widget.phase === 'focus' ? 1 - pct : 0)
  const cyclePct = widget.total_sessions > 0 ? (cycleDone / widget.total_sessions) * 100 : 0
  const upcoming = nextPhaseInfo(widget)
  const sessionText = `Sessão ${Math.min(widget.sessions_completed + 1, widget.total_sessions)}/${widget.total_sessions}`

  const toggle = () => onAction({ command: 'pomodoro.toggle', args: { widget_state: widget } })
  const skip   = (e: React.MouseEvent) => { e.stopPropagation(); onAction({ command: 'pomodoro.skip',   args: { widget_state: widget } }) }
  const reset  = (e: React.MouseEvent) => { e.stopPropagation(); onAction({ command: 'pomodoro.reset',  args: { widget_state: widget } }) }

  const controls = (
    <div
      className="flex items-center justify-center"
      style={{ gap: compact ? S(8) : S(12) }}
      onClick={e => e.stopPropagation()}
    >
      <ControlButton onClick={skip} title="Pular fase" compact={compact}>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <polygon points="5 4 15 12 5 20" />
          <line x1="19" y1="5" x2="19" y2="19" />
        </svg>
      </ControlButton>

      <button
        onClick={toggle}
        className="touchable"
        aria-label={isRunning ? 'Pausar Pomodoro' : 'Iniciar Pomodoro'}
        style={{
          width: S(compact ? 30 : 44),
          height: S(compact ? 30 : 44),
          borderRadius: '50%',
          background: `color-mix(in srgb, ${color} ${isRunning ? 20 : 12}%, transparent)`,
          border: `1.5px solid color-mix(in srgb, ${color} 40%, transparent)`,
          color: color,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0,
        }}
      >
        {isRunning ? (
          <svg width={compact ? 13 : 18} height={compact ? 13 : 18} viewBox="0 0 24 24" fill="currentColor">
            <rect x="6" y="4" width="4" height="16" rx="1.5"/>
            <rect x="14" y="4" width="4" height="16" rx="1.5"/>
          </svg>
        ) : (
          <svg width={compact ? 13 : 18} height={compact ? 13 : 18} viewBox="0 0 24 24" fill="currentColor">
            <polygon points="8 4 20 12 8 20" />
          </svg>
        )}
      </button>

      <ControlButton onClick={reset} title="Reiniciar fase" compact={compact}>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
          <path d="M3 3v5h5" />
        </svg>
      </ControlButton>
    </div>
  )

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
        padding: compact ? (compactForScale ? '10px 14px' : '8px 12px') : '12px 16px 10px',
        gap: compact ? 6 : 6,
      }}
    >
      {/* Glow de topo só enquanto roda (motion = informação) */}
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

      <Nameplate
        label={widgetTitle('pomodoro', widget.label)}
        meta={
          <>
            {isRunning && <LiveDot color={color} />}
            <span style={{ color: 'var(--text-secondary)' }}>{sessionText}</span>
          </>
        }
      />

      {compact ? (
        // ── Régua horizontal: tempo + fase + controles + trilho ──
        <>
          <div className="flex-1 flex items-center" style={{ gap: S(10), minWidth: 0 }}>
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: P(compactForScale ? 30 : 26),
                fontWeight: 600,
                color: isRunning ? 'var(--text-primary)' : 'var(--text-tertiary)',
                fontFeatureSettings: '"tnum"',
                letterSpacing: '-0.03em',
                lineHeight: 1,
                transition: 'color 400ms ease',
                whiteSpace: 'nowrap',
              }}
            >
              {fmt(displayed).slice(0, 2)}
              <span style={{ color: isRunning ? color : 'var(--text-disabled)', opacity: 0.7 }}>:</span>
              {fmt(displayed).slice(3)}
            </span>
            <span
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: S(9),
                fontWeight: 600,
                letterSpacing: '0.1em',
                color: isRunning ? color : 'var(--text-disabled)',
                textTransform: 'uppercase',
                transition: 'color 300ms ease',
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
              }}
            >
              {PHASE_LABEL[widget.phase]}
            </span>
            <div style={{ flex: 1 }} />
            {controls}
          </div>
          <CalibrationRail value={pct * 100} accent={color} height={5} divisions={12} majorEvery={3} />
        </>
      ) : form.roomy ? (
        // ── 3–4 linhas: tempo dentro do anel + próxima fase + ciclo ──
        <>
          <PhaseTabs phase={widget.phase} narrow={form.narrow} />
          <div className="flex-1 flex items-center justify-center" style={{ minHeight: 0 }}>
            <div className="relative flex items-center justify-center" style={{ width: S(ringSize), height: S(ringSize) }}>
              <svg
                className={isRunning ? 'ring-pulse-active' : undefined}
                viewBox="0 0 136 136"
                style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', color }}
              >
                <circle cx="68" cy="68" r={R} fill="none" stroke="var(--surface-3)" strokeWidth="5.5" opacity="0.4" />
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
                  style={{ transition: 'opacity 400ms ease' }}
                />
              </svg>
              <div className="relative flex flex-col items-center" style={{ gap: 4 }}>
                <span
                  style={{
                    fontFamily: 'var(--font-mono)',
                    fontSize: P(form.stage ? 46 : 34),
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
                  fontSize: S(9),
                  fontWeight: 600,
                  letterSpacing: '0.12em',
                  color: isRunning ? color : 'var(--text-disabled)',
                  textTransform: 'uppercase',
                  transition: 'color 300ms ease',
                }}>
                  {PHASE_LABEL[widget.phase]}
                </span>
              </div>
            </div>
          </div>
          <div className="flex items-center justify-between" style={{ flexShrink: 0, gap: 8, minWidth: 0 }}>
            <span
              className="instrument-meta"
              style={{ color: 'var(--text-disabled)', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', flex: 1 }}
            >
              {`A seguir ${upcoming.label} ${fmt(upcoming.duration)}`}
            </span>
            <div style={{ flexShrink: 0 }}>
              <SessionDots completed={widget.sessions_completed} total={widget.total_sessions} color={color} phase={widget.phase} />
            </div>
          </div>
          <CalibrationRail value={cyclePct} accent={color} height={4} divisions={widget.total_sessions || 4} majorEvery={1} cursor={false} />
          {controls}
        </>
      ) : (
        // ── 2 linhas: anel + abas + controles ──
        <>
          <PhaseTabs phase={widget.phase} narrow={form.narrow} />
          <div className="flex-1 flex items-center justify-center" style={{ padding: '0 4px', minHeight: 0 }}>
            <div className="relative flex items-center justify-center" style={{ width: S(ringSize), height: S(ringSize) }}>
              <svg
                className={isRunning ? 'ring-pulse-active' : undefined}
                viewBox="0 0 136 136"
                style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', color }}
              >
                <circle cx="68" cy="68" r={R} fill="none" stroke="var(--surface-3)" strokeWidth="5.5" opacity="0.4" />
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
                  style={{ transition: 'opacity 400ms ease' }}
                />
              </svg>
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
                  fontSize: S(8),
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
          {controls}
        </>
      )}
    </div>
  )
}

// ── Sub-componentes ───────────────────────────────────────────────────────

function PhaseTabs({ phase, narrow = false }: { phase: PomodoroPhase; narrow?: boolean }) {
  const tabs: { key: PomodoroPhase; label: string }[] = [
    { key: 'focus',       label: 'Foco' },
    { key: 'short_break', label: 'Pausa' },
    { key: 'long_break',  label: narrow ? 'Longa' : 'Pausa Longa' },
  ]
  return (
    <div
      className="flex items-center"
      style={{ gap: S(4), flexShrink: 0 }}
    >
      {tabs.map(t => {
        const active = t.key === phase
        const color = PHASE_COLOR[t.key]
        return (
          <div
            key={t.key}
            style={{
              padding: `${S(3)} ${S(8)}`,
              borderRadius: 6,
              background: active ? `color-mix(in srgb, ${color} 15%, transparent)` : 'transparent',
              border: `1px solid ${active ? `color-mix(in srgb, ${color} 30%, transparent)` : 'transparent'}`,
              transition: 'background 300ms ease, border-color 300ms ease',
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
              transition: 'background 300ms ease, border-color 300ms ease',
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
      type="button"
      onClick={onClick}
      title={title}
      aria-label={title}
      className="touchable"
      style={{
        width: S(compact ? 26 : 30),
        height: S(compact ? 26 : 30),
        borderRadius: 9,
        background: 'var(--surface-2)',
        border: '1px solid var(--border)',
        color: 'var(--text-tertiary)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        flexShrink: 0,
      }}
    >
      {children}
    </button>
  )
}
