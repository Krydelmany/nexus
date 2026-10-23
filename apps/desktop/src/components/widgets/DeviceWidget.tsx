import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Widget, TimerWidget, StatWidget, TextWidget, SliderWidget, MediaPlayerWidget, HtmlWidget, SystemMonitorWidget, PomodoroWidget, ButtonGridWidget, ReminderWidget, WidgetSize, WeatherWidget, WeatherCondition, ClockWidget, StopwatchWidget, BatteryWidget, ActionPanelWidget } from 'shared-types'
import { DEFAULT_WIDGET_SIZE, getWidgetLayoutMetrics, widgetTitle, MEDIA_IDLE_TITLE, DEVICE_THEME_TOKENS_LIGHT, isThemeAdaptiveHtml } from 'shared-types'
import { SIZE_HEIGHT, SIZE_COL_SPAN, calcWidth, buildHtmlPreviewSrcDoc } from '../../utils/htmlWidgetPreview'
import { SkinSurface } from './SkinSurface'
import { PreviewFrame } from '../shared/PreviewFrame'
import type { PreviewFrameHandle } from '../shared/PreviewFrame'
import { skinHtmlOf } from '../../utils/skinPreview'

/**
 * Espelhos visuais dos widgets do device — cópias ESTÁTICAS 1:1 dos componentes
 * de apps/device/src/components/widgets/, nos PX REAIS do palco 800×480 (células
 * de 100/210px, fontes 36–50px). Quem reduz é o DeviceMiniature/WidgetMiniature
 * via transform: scale. Quando um perfil amplia a interface, o espelho recebe
 * os mesmos limites locais de escala e composições compactas do device, sem
 * estourar a altura física dos cards.
 *
 * Gramática (memória feedback-device-visual-grammar + device real): cantos 26px,
 * fundo neutro var(--surface-1), borda hairline 0.07, sem ícone de header, dado
 * principal mono gigante, acento só no CONTEÚDO. Ao mudar um widget no device,
 * atualizar o espelho correspondente aqui.
 */

// Tinta do card (= `ink` do widgetForm do device): o texto principal do tema numa
// opacidade, para mídia e clima acompanharem o modo claro em vez de fixar branco.
const ink = (percent: number) => `color-mix(in srgb, var(--text-primary) ${percent}%, transparent)`

export function DeviceWidget({
  widget,
  onEditConfig,
  currentColumns = 2,
  uiScale = 1,
  mode = 'dark',
}: {
  widget: Widget
  onEditConfig?: (widget: HtmlWidget) => void
  currentColumns?: number
  uiScale?: number
  mode?: 'light' | 'dark'
}) {
  const metrics = getWidgetLayoutMetrics(widget, currentColumns, uiScale)
  let content: React.ReactNode
  // Com skin, o device troca o card nativo pela skin — o espelho faz o mesmo.
  const skinHtml = skinHtmlOf(widget)

  if (skinHtml) content = <SkinSurface widget={widget} html={skinHtml} columns={currentColumns} />
  else switch (widget.type) {
    case 'timer':
      content = <TimerWidgetPreview widget={widget} />
      break
    case 'pomodoro':
      content = <PomodoroWidgetPreview widget={widget} compactForScale={metrics.compactForScale} />
      break
    case 'stat':
      content = <StatWidgetPreview widget={widget} />
      break
    case 'weather':
      content = <WeatherPreview widget={widget} compactForScale={metrics.compactForScale} mode={mode} />
      break
    case 'text':
      content = <TextWidgetPreview widget={widget} />
      break
    case 'slider':
      content = <SliderWidgetPreview widget={widget} />
      break
    case 'media_player':
      content = <MediaPlayerPreview widget={widget} compactForScale={metrics.compactForScale} mode={mode} />
      break
    case 'button_grid':
      content = <ButtonGridPreview widget={widget} />
      break
    case 'reminder':
      content = <ReminderPreview widget={widget} />
      break
    case 'html':
      content = <HtmlWidgetPreview widget={widget} onEdit={onEditConfig} currentColumns={currentColumns} mode={mode} />
      break
    case 'system_monitor':
      content = <SystemMonitorPreview widget={widget} />
      break
    case 'clock':
      content = <ClockPreview widget={widget} />
      break
    case 'stopwatch':
      content = <StopwatchPreview widget={widget} />
      break
    case 'battery':
      content = <BatteryPreview widget={widget} />
      break
    case 'action_panel':
      content = <ActionPanelPreview widget={widget} />
      break
    default:
      content = (
        <div style={{ ...CARD, padding: '10px 14px' }}>
          <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: 'var(--text-tertiary)' }}>{widget.label || widget.type}</span>
        </div>
      )
  }

  return (
    <div
      style={{
        '--profile-ui-scale': String(metrics.requestedScale),
        '--primary-ui-scale': String(metrics.primaryScale),
        '--ui-scale': String(metrics.contentScale),
        height: '100%',
      } as React.CSSProperties}
      data-widget-size={metrics.size}
      data-profile-scaled={metrics.isScaled ? 'true' : 'false'}
    >
      {content}
    </div>
  )
}

// ── Base compartilhada ──────────────────────────────────────────────────────

// .widget-card do device: raio canônico 26px + fundo/borda neutros.
const CARD: React.CSSProperties = {
  background: 'var(--surface-1)',
  border: '1px solid rgba(255,255,255,0.07)',
  borderRadius: 26,
  overflow: 'hidden',
  height: '100%',
  position: 'relative',
}

function LiveDot({ color, size = 5 }: { color: string, size?: number }) {
  return (
    <span
      className="indicator-breathe"
      style={{ width: size, height: size, borderRadius: '50%', background: color, boxShadow: `0 0 6px ${color}`, flexShrink: 0 }}
    />
  )
}

function sizeOf(widget: Widget): WidgetSize {
  return (widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small') as WidgetSize
}

// Histórico determinístico para sparklines/gráficos de preview — o device
// acumula amostras reais em memória; o espelho é stateless, então desenha uma
// curva plausível em torno do valor atual (só ornamento, opacity reduzida).
function fakeHistory(seed: number, n: number): number[] {
  return Array.from({ length: n }, (_, i) => {
    const t = i / (n - 1)
    const wave = Math.sin(t * Math.PI * 2 + (seed % 7)) * Math.sin(t * 9 + (seed % 3))
    return Math.max(0, seed * (0.82 + 0.18 * wave))
  })
}

// ── ButtonGrid (deck) — igual ao device: SEM card externo, cada botão é um
// widget-card próprio (ButtonCard.tsx: chip 38 + label 13, gap 10 entre cards) ──

function ButtonGridPreview({ widget }: { widget: ButtonGridWidget }) {
  const buttons = widget.buttons ?? []
  const columns = widget.columns ?? (buttons.length <= 4 ? 2 : buttons.length <= 9 ? 3 : 4)
  const rows = Math.max(1, Math.ceil(buttons.length / columns))
  const density = rows >= 4 ? 'dense' : rows === 3 ? 'compact' : 'comfortable'
  const horizontal = density !== 'comfortable'
  const gap = rows >= 4 ? 4 : rows === 3 ? 6 : 10
  const chipSize = density === 'dense' ? 24 : density === 'compact' ? 30 : 34
  const iconSize = density === 'dense' ? 15 : density === 'compact' ? 17 : 19

  return (
    <div style={{
      width: '100%', height: '100%',
      display: 'grid', gap,
      gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
      gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))`,
    }} data-density={density}>
      {buttons.map((b, i) => {
        const accentColor = b.accent || 'var(--accent)'
        const showImage = Boolean(b.icon_b64)
        const chip = chipSize + (showImage ? 6 : 0)
        return (
          <div key={i} data-density={density} style={{
            ...CARD,
            display: 'flex', flexDirection: horizontal ? 'row' : 'column', alignItems: 'center', justifyContent: 'center',
            gap: density === 'dense' ? 5 : density === 'compact' ? 7 : 5,
            padding: density === 'dense' ? '4px 6px' : density === 'compact' ? '6px 8px' : '8px 10px',
            minWidth: 0, minHeight: 0, textAlign: horizontal ? 'left' : 'center',
          }}>
            {(showImage || b.icon) && (
              <span style={{
                width: `calc(${chip}px * var(--ui-scale, 1))`,
                height: `calc(${chip}px * var(--ui-scale, 1))`,
                borderRadius: density === 'dense' ? 9 : 11, flexShrink: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                // Mesmo par chip/acento do ButtonCard do device: imagem ganha anel
                // e halo na cor da marca; emoji fica no fundo sutil padrão.
                background: showImage
                  ? `color-mix(in srgb, ${accentColor} 12%, var(--surface-2))`
                  : `color-mix(in srgb, ${accentColor} 14%, var(--surface-1))`,
                boxShadow: showImage
                  ? `0 0 0 1px color-mix(in srgb, ${accentColor} 22%, transparent), 0 4px 14px color-mix(in srgb, ${accentColor} 14%, transparent)`
                  : undefined,
              }}>
                {showImage
                  ? <img src={b.icon_b64} alt="" style={{
                      width: '74%', height: '74%', display: 'block', objectFit: 'contain',
                      filter: 'drop-shadow(0 1px 2px rgba(0,0,0,0.45))',
                    }} />
                  : <span style={{ fontSize: `calc(${iconSize}px * var(--ui-scale, 1))`, lineHeight: 1 }}>{b.icon}</span>}
              </span>
            )}
            <div style={{
              display: 'flex', flexDirection: 'column', alignItems: horizontal ? 'flex-start' : 'center',
              gap: density === 'dense' ? 0 : 2, width: horizontal ? 'auto' : '100%',
              flex: horizontal ? 1 : undefined, minWidth: 0,
            }}>
              <span style={{
                color: 'var(--text-primary)', fontFamily: 'var(--font-sans)',
                fontSize: `calc(${density === 'dense' ? 11 : density === 'compact' ? 12 : 13}px * var(--ui-scale, 1))`,
                fontWeight: 700, lineHeight: 1.1, letterSpacing: '0.01em',
                whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '100%',
              }}>
                {b.label}
              </span>
              {b.sublabel && (
                <span style={{
                  color: 'var(--text-tertiary)', fontFamily: 'var(--font-sans)',
                  fontSize: `calc(${density === 'dense' ? 7.5 : density === 'compact' ? 8 : 9}px * var(--ui-scale, 1))`,
                  fontWeight: 500, lineHeight: 1.1, textTransform: 'uppercase', letterSpacing: '0.06em',
                  whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '100%',
                }}>
                  {b.sublabel}
                </span>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

// ── Reminder — device ReminderWidget.tsx: título 22, estado 14 mono, botão 54 ──

function ReminderPreview({ widget }: { widget: ReminderWidget }) {
  const accent = widget.done ? 'var(--success)' : widget.due ? 'var(--timer-orange)' : 'var(--stat-cyan)'
  const state = widget.done ? '✓ Feito hoje' : widget.due ? 'HORA DE FAZER' : `Agendado · ${widget.time}`
  return (
    <div className="widget-card" style={{
      ...CARD,
      border: `1px solid color-mix(in srgb, ${accent} ${widget.due ? 45 : 14}%, transparent)`,
      display: 'flex', flexDirection: 'column', justifyContent: 'space-between', padding: 16,
    }}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, minWidth: 0 }}>
        <span style={{
          fontFamily: 'var(--font-sans)', fontWeight: 700,
          fontSize: 'calc(22px * var(--primary-ui-scale, var(--ui-scale, 1)))', lineHeight: 1.1,
          color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
        }}>
          {widget.title}
        </span>
        <span style={{
          fontFamily: 'var(--font-sans)', fontSize: 'calc(14px * var(--ui-scale, 1))', letterSpacing: '0.06em',
          textTransform: 'uppercase', color: accent, fontWeight: 600,
        }}>
          {state}
        </span>
      </div>
      <div style={{
        width: '100%', minHeight: 54, marginTop: 12, borderRadius: 12,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontFamily: 'var(--font-sans)', fontWeight: 700, fontSize: 'calc(15px * var(--ui-scale, 1))', letterSpacing: '0.01em',
        background: widget.done ? 'transparent' : accent,
        color: widget.done ? 'var(--text-tertiary)' : '#0c0c0e',
        border: widget.done ? '1px solid var(--border)' : 'none',
        boxShadow: widget.done ? 'none' : `0 4px 16px color-mix(in srgb, ${accent} 28%, transparent)`,
      }}>
        {widget.done ? 'Desmarcar' : 'Marcar como feito'}
      </div>
    </div>
  )
}

// ── Timer — device TimerWidget.tsx: anel espelhado (esvazia pela direita),
// variantes large (anel 120 + tempo 48) e compacta (anel 64 + tempo 26) ──

const TIMER_R = 40
const TIMER_CIRC = 2 * Math.PI * TIMER_R
const TIMER_TICKS = Array.from({ length: 12 }, (_, i) => {
  const angle = (i * 30 - 90) * (Math.PI / 180)
  return {
    x1: 52 + Math.cos(angle) * (TIMER_R + 3),
    y1: 52 + Math.sin(angle) * (TIMER_R + 3),
    x2: 52 + Math.cos(angle) * (TIMER_R + 7),
    y2: 52 + Math.sin(angle) * (TIMER_R + 7),
  }
})

function TimerWidgetPreview({ widget }: { widget: TimerWidget }) {
  const pct = widget.duration > 0 ? widget.remaining / widget.duration : 0
  const offset = TIMER_CIRC * (1 - pct)
  const mins = Math.floor((widget.remaining || 0) / 60)
  const secs = (widget.remaining || 0) % 60
  const orange = 'var(--timer-accent, var(--timer-orange))'

  const isLarge = sizeOf(widget) === 'large' || sizeOf(widget) === 'screen'
  const ringSize = isLarge ? 120 : 64
  const strokeScale = 104 / ringSize

  return (
    <div className="widget-card" style={{
      ...CARD,
      display: 'flex', alignItems: 'center',
      padding: isLarge ? '16px 20px' : '10px 14px',
      gap: `calc(${isLarge ? 20 : 12}px * var(--ui-scale, 1))`,
    }}>
      <div style={{
        position: 'relative',
        width: `calc(${ringSize}px * var(--ui-scale, 1))`,
        height: `calc(${ringSize}px * var(--ui-scale, 1))`,
        flexShrink: 0,
      }}>
        <svg className="timer-ring" viewBox="0 0 104 104" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}>
          {TIMER_TICKS.map((t, i) => (
            <line key={i} x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2}
              stroke={widget.running ? orange : 'var(--surface-3)'}
              strokeWidth={1.2 * strokeScale} strokeLinecap="round"
              opacity={i % 3 === 0 ? 0.6 : 0.25} />
          ))}
          <circle cx="52" cy="52" r={TIMER_R} fill="none" stroke="var(--surface-3)" strokeWidth={3 * strokeScale} opacity="0.5" />
          <circle className="timer-arc" cx="52" cy="52" r={TIMER_R} fill="none" stroke={orange}
            strokeWidth={3.5 * strokeScale} strokeLinecap="round"
            strokeDasharray={TIMER_CIRC} strokeDashoffset={offset}
            transform="translate(104 0) scale(-1 1) rotate(-90 52 52)"
            opacity={widget.running ? 1 : 0.35} />
        </svg>
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'center', minWidth: 0, gap: isLarge ? 6 : 2 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
          <span style={{
            color: 'var(--text-tertiary)', fontFamily: 'var(--font-sans)',
            fontSize: `calc(${isLarge ? 13 : 11}px * var(--ui-scale, 1))`, fontWeight: 500,
            letterSpacing: '0.02em', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
          }}>
            {widgetTitle('timer', widget.label)}
          </span>
          {widget.running && <LiveDot color={orange} />}
        </div>
        <span style={{
          fontFamily: 'var(--font-sans)',
          fontSize: `calc(${isLarge ? 48 : 26}px * var(--primary-ui-scale, var(--ui-scale, 1)))`, fontWeight: 600,
          color: widget.running ? 'var(--text-primary)' : 'var(--text-tertiary)',
          fontFeatureSettings: '"tnum"', letterSpacing: '-0.03em', lineHeight: 1,
        }}>
          {String(mins).padStart(2, '0')}
          <span style={{ color: widget.running ? orange : 'var(--text-disabled)', opacity: 0.7 }}>:</span>
          {String(secs).padStart(2, '0')}
        </span>
        <span style={{
          fontFamily: 'var(--font-sans)',
          fontSize: `calc(${isLarge ? 10 : 9}px * var(--ui-scale, 1))`, fontWeight: 600,
          letterSpacing: '0.1em', textTransform: 'uppercase',
          color: widget.running ? orange : 'var(--text-disabled)',
        }}>
          {widget.running ? 'Em progresso' : 'Pausado'}
        </span>
      </div>
    </div>
  )
}

// ── Pomodoro — proporções do device (anel 96 viewBox 136, tabs de fase, play 44).
// Anel NÃO espelhado: o PomodoroWidget do device ainda não espelha (refactor futuro). ──

function PomodoroWidgetPreview({
  widget,
  compactForScale = false,
}: {
  widget: PomodoroWidget
  compactForScale?: boolean
}) {
  const PHASE_COLOR: Record<string, string> = {
    focus: 'var(--timer-orange)', short_break: 'var(--success)', long_break: 'var(--stat-cyan)',
  }
  const PHASE_LABEL: Record<string, string> = {
    focus: 'Foco', short_break: 'Pausa', long_break: 'Pausa longa',
  }
  const color = PHASE_COLOR[widget.phase] ?? 'var(--timer-orange)'
  const total = widget.phase === 'focus' ? widget.work_duration
    : widget.phase === 'short_break' ? widget.short_break_duration
    : widget.long_break_duration
  const pct = total > 0 ? widget.remaining / total : 0
  const R = 52
  const circ = 2 * Math.PI * R
  const offset = circ * (1 - pct)
  const mins = Math.floor((widget.remaining || 0) / 60)
  const secs = (widget.remaining || 0) % 60
  const cap = Math.min(widget.total_sessions, 8)

  return (
    <div
      className="widget-card"
      data-layout={compactForScale ? 'scaled-compact' : 'standard'}
      style={{ ...CARD, display: 'flex', flexDirection: 'column' }}
    >
      {/* Header: label + dots de sessão */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: compactForScale ? '8px 12px 0' : '10px 14px 0',
      }}>
        <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 500, color: 'var(--text-tertiary)', fontFamily: 'var(--font-sans)' }}>
          {widgetTitle('pomodoro', widget.label)}
        </span>
        {compactForScale ? (
          <span style={{
            fontFamily: 'var(--font-sans)', fontSize: 'calc(10px * var(--ui-scale, 1))',
            fontWeight: 600, color: 'var(--text-secondary)',
          }}>
            Sessão {Math.min(widget.sessions_completed + 1, widget.total_sessions)}/{widget.total_sessions}
          </span>
        ) : (
          <div style={{ display: 'flex', gap: 3 }}>
            {Array.from({ length: cap }, (_, i) => (
              <div key={i} style={{ width: 5, height: 5, borderRadius: '50%', background: i < widget.sessions_completed ? color : 'var(--surface-3)' }} />
            ))}
          </div>
        )}
      </div>
      {/* Tabs de fase */}
      {!compactForScale && <div style={{ display: 'flex', gap: 4, padding: '6px 14px 0' }}>
        {(['focus', 'short_break', 'long_break'] as const).map(phase => {
          const active = widget.phase === phase
          return (
            <span key={phase} style={{
              padding: '3px 8px', borderRadius: 6, fontSize: 'calc(9px * var(--ui-scale, 1))', fontWeight: 600,
              letterSpacing: '0.08em', textTransform: 'uppercase', fontFamily: 'var(--font-sans)',
              background: active ? `color-mix(in srgb, ${PHASE_COLOR[phase]} 15%, transparent)` : 'transparent',
              border: `1px solid ${active ? `color-mix(in srgb, ${PHASE_COLOR[phase]} 30%, transparent)` : 'transparent'}`,
              color: active ? PHASE_COLOR[phase] : 'var(--text-disabled)',
            }}>
              {PHASE_LABEL[phase]}
            </span>
          )
        })}
      </div>}
      {/* Anel + tempo */}
      <div style={{
        flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: 0,
        padding: compactForScale ? '0 12px' : '0 16px',
      }}>
        <div style={{
          position: 'relative',
          width: `calc(${compactForScale ? 86 : 96}px * var(--ui-scale, 1))`,
          height: `calc(${compactForScale ? 86 : 96}px * var(--ui-scale, 1))`,
          display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
        }}>
          <svg className="timer-ring" viewBox="0 0 136 136" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}>
            <circle cx="68" cy="68" r={R} fill="none" stroke="var(--surface-3)" strokeWidth="5.5" />
            <circle className="timer-arc" cx="68" cy="68" r={R} fill="none" stroke={color} strokeWidth="6"
              strokeLinecap="round" strokeDasharray={circ} strokeDashoffset={offset} transform="rotate(-90 68 68)" />
          </svg>
          <span style={{
            position: 'relative', fontFamily: 'var(--font-sans)',
            fontSize: 'calc(22px * var(--primary-ui-scale, var(--ui-scale, 1)))',
            fontWeight: 600, lineHeight: 1, color: 'var(--text-primary)', fontFeatureSettings: '"tnum"',
          }}>
            {String(mins).padStart(2, '0')}:{String(secs).padStart(2, '0')}
          </span>
          <span style={{
            position: 'relative', marginTop: 2, fontFamily: 'var(--font-sans)',
            fontSize: `calc(${compactForScale ? 10 : 8}px * var(--ui-scale, 1))`,
            fontWeight: 600, letterSpacing: '0.1em', textTransform: 'uppercase', color,
          }}>
            {PHASE_LABEL[widget.phase]}
          </span>
        </div>
      </div>
      {/* Controles estáticos */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        gap: compactForScale ? 10 : 12,
        padding: compactForScale ? '2px 12px 8px' : '4px 16px 10px',
      }}>
        <div style={{ width: `calc(${compactForScale ? 28 : 30}px * var(--ui-scale, 1))`, height: `calc(${compactForScale ? 28 : 30}px * var(--ui-scale, 1))`, borderRadius: 10, background: 'var(--surface-2)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="var(--text-tertiary)"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z" /></svg>
        </div>
        <div style={{ width: `calc(${compactForScale ? 40 : 44}px * var(--ui-scale, 1))`, height: `calc(${compactForScale ? 40 : 44}px * var(--ui-scale, 1))`, borderRadius: '50%', background: `color-mix(in srgb, ${color} 22%, var(--surface-1))`, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          {widget.running ? (
            <svg width="16" height="16" viewBox="0 0 24 24" fill={color}><rect x="6" y="4" width="4" height="16" rx="1.5" /><rect x="14" y="4" width="4" height="16" rx="1.5" /></svg>
          ) : (
            <svg width="16" height="16" viewBox="0 0 24 24" fill={color}><polygon points="8 4 20 12 8 20" /></svg>
          )}
        </div>
        <div style={{ width: `calc(${compactForScale ? 28 : 30}px * var(--ui-scale, 1))`, height: `calc(${compactForScale ? 28 : 30}px * var(--ui-scale, 1))`, borderRadius: 10, background: 'var(--surface-2)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--text-tertiary)" strokeWidth="2"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" /><path d="M3 3v5h5" /></svg>
        </div>
      </div>
    </div>
  )
}

// ── Stat — device StatWidget.tsx: label 11 + dot, valor 40 mono, sparkline ──

function StatWidgetPreview({ widget }: { widget: StatWidget }) {
  const isLoading = widget.value === '--'
  const accent = 'var(--stat-accent, var(--stat-cyan))'
  const num = parseFloat(widget.value)
  const hasSpark = !isLoading && !isNaN(num)

  const sparkW = 100
  const sparkH = 14
  let sparkPath = ''
  if (hasSpark) {
    const history = fakeHistory(Math.abs(num) || 1, 20)
    const min = Math.min(...history)
    const max = Math.max(...history)
    const range = max - min || 1
    const step = sparkW / (history.length - 1)
    sparkPath = history
      .map((v, i) => `${i === 0 ? 'M' : 'L'}${(i * step).toFixed(1)},${(sparkH - ((v - min) / range) * sparkH * 0.85 - sparkH * 0.075).toFixed(1)}`)
      .join(' ')
  }

  return (
    <div className="widget-card" style={{ ...CARD, display: 'flex', flexDirection: 'column', padding: '10px 14px' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 'auto' }}>
        <span style={{ color: 'var(--text-tertiary)', fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 500, letterSpacing: '0.02em' }}>
          {widget.label}
        </span>
        <LiveDot color={accent} />
      </div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, marginTop: 'auto', minWidth: 0 }}>
        <span className={isLoading ? 'animate-pulse' : ''} style={{
          fontFamily: 'var(--font-sans)', fontSize: 'calc(40px * var(--primary-ui-scale, var(--ui-scale, 1)))', fontWeight: 600,
          color: isLoading ? 'var(--text-disabled)' : 'var(--text-primary)',
          fontFeatureSettings: '"tnum"', letterSpacing: '-0.04em', lineHeight: 1,
          minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
        }}>
          {widget.value}
        </span>
        {widget.unit && !isLoading && (
          <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 500, color: accent, opacity: 0.7, letterSpacing: '0.02em', flexShrink: 0 }}>
            {widget.unit}
          </span>
        )}
      </div>
      {hasSpark ? (
        <div style={{ marginTop: 4, opacity: 0.6 }}>
          <svg width="100%" height={sparkH} viewBox={`0 0 ${sparkW} ${sparkH}`} preserveAspectRatio="none">
            <path d={`${sparkPath} L${sparkW},${sparkH} L0,${sparkH} Z`} fill={accent} opacity="0.1" />
            <path d={sparkPath} fill="none" stroke={accent} strokeWidth="1.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
          </svg>
        </div>
      ) : widget.last_updated ? (
        <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(9px * var(--ui-scale, 1))', color: 'var(--text-disabled)', marginTop: 2, letterSpacing: '0.03em' }}>
          {widget.last_updated}
        </span>
      ) : null}
    </div>
  )
}

// ── Weather — hero card do device (exceção deliberada: gradiente de céu) ──

const WEATHER_SKY: Record<string, [string, string]> = {
  'clear-day':    ['#47A4E8', '#2E66C2'],
  'clear-night':  ['#2E3D6B', '#151B33'],
  'clouds-day':   ['#7286A0', '#4A5A70'],
  'clouds-night': ['#3A4560', '#1C2338'],
  fog:            ['#6B7480', '#3D434D'],
  rain:           ['#54718F', '#2C3D50'],
  storm:          ['#4C4668', '#262138'],
  snow:           ['#7E96AC', '#4E5F6F'],
}

function weatherGradient(condition: WeatherCondition, isDay: boolean, mode: 'light' | 'dark'): string {
  const key = (condition === 'clear' || condition === 'clouds')
    ? `${condition}-${isDay ? 'day' : 'night'}`
    : condition
  const [top, bottom] = WEATHER_SKY[key] ?? WEATHER_SKY['clouds-day']
  // Mesmo céu lavado do device no modo claro.
  if (mode === 'light') {
    return `linear-gradient(180deg, color-mix(in srgb, ${top} 30%, var(--surface-1)) 0%, color-mix(in srgb, ${bottom} 42%, var(--surface-1)) 100%)`
  }
  return `linear-gradient(180deg, ${top} 0%, ${bottom} 100%)`
}

function weatherCloud(fill: string) {
  return <path d="M9 30a7 7 0 0 1-.7-14 9.5 9.5 0 0 1 18.3-3A7.2 7.2 0 0 1 26 30H9z" fill={fill} />
}

// Preview estático (sem animação idle — essa só existe no device real via
// keyframes de apps/device/index.css), mesma linguagem visual (ícone com
// volume/preenchido, não stroke fino). Tamanho 42 = device real.
function WeatherConditionIcon({ condition, isDay }: { condition: WeatherCondition, isDay: boolean }) {
  if (condition === 'clear') {
    return isDay ? (
      <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
        <defs><radialGradient id="pv-sun" cx="40%" cy="35%" r="65%"><stop offset="0%" stopColor="#FFF3CE" /><stop offset="100%" stopColor="#FFD34D" /></radialGradient></defs>
        {Array.from({ length: 8 }).map((_, i) => (
          <rect key={i} x="19.5" y="1" width="3" height="6" rx="1.5" fill="#FFD34D" opacity="0.9" transform={`rotate(${i * 45} 21 21)`} />
        ))}
        <circle cx="21" cy="21" r="11" fill="url(#pv-sun)" />
      </svg>
    ) : (
      <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
        <defs><radialGradient id="pv-moon" cx="35%" cy="30%" r="75%"><stop offset="0%" stopColor="#FFFFFF" /><stop offset="100%" stopColor="#D6D2F2" /></radialGradient></defs>
        {/* Crescente Lucide — mesmo enquadramento do device (translate 5,5 / scale 1.7 em viewBox 42) */}
        <g transform="translate(5,5) scale(1.7)">
          <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" fill="url(#pv-moon)" />
        </g>
      </svg>
    )
  }
  if (condition === 'fog') {
    return (
      <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
        <rect x="6" y="14" width="30" height="4" rx="2" fill="#B8BEC9" opacity="0.7" />
        <rect x="3" y="21" width="36" height="4" rx="2" fill="#B8BEC9" />
        <rect x="9" y="28" width="24" height="4" rx="2" fill="#B8BEC9" opacity="0.7" />
      </svg>
    )
  }
  if (condition === 'clouds') {
    return (
      <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
        {!isDay && <circle cx="27" cy="12" r="7" fill="#EDEAFF" opacity="0.95" />}
        {weatherCloud(isDay ? '#F2F5FA' : '#C3CBDD')}
      </svg>
    )
  }
  if (condition === 'rain') {
    return (
      <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
        {weatherCloud('#DCE5F0')}
        {[13, 21, 29].map(x => <ellipse key={x} cx={x} cy="32" rx="1.6" ry="3" fill="#9CC7F5" />)}
      </svg>
    )
  }
  if (condition === 'storm') {
    return (
      <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
        {weatherCloud('#C9C3E4')}
        <polygon points="24,26 18,35 22,35 19,42 30,30 25,30 27,26" fill="#FFD34D" />
      </svg>
    )
  }
  // snow
  return (
    <svg width="42" height="42" viewBox="0 0 42 42" fill="none">
      {weatherCloud('#EAF6FA')}
      {[13, 21, 29].map(x => <circle key={x} cx={x} cy="32" r="1.8" fill="#BDE9F5" />)}
    </svg>
  )
}

const WEATHER_TREND_TEXT: Record<WeatherWidget['temp_trend'], string> = {
  up: 'Hoje a temperatura será mais alta que a de ontem',
  down: 'Hoje a temperatura será mais baixa que a de ontem',
  same: 'Hoje a temperatura fica parecida com a de ontem',
}

function WeatherPreview({
  widget,
  compactForScale = false,
  mode = 'dark',
}: {
  widget: WeatherWidget
  compactForScale?: boolean
  mode?: 'light' | 'dark'
}) {
  const isLoading = widget.value === '--'
  const isDay = widget.is_day ?? true
  const displayTemp = isLoading ? '--' : Math.round(parseFloat(widget.value))

  return (
    <div className="widget-card" data-layout={compactForScale ? 'scaled-compact' : 'standard'} style={{
      height: '100%', position: 'relative', overflow: 'hidden',
      display: 'flex', flexDirection: 'column',
      borderRadius: 26,
      padding: compactForScale ? '14px 16px 12px' : '18px 20px 16px',
      background: weatherGradient(widget.condition, isDay, mode),
      boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.16), inset 0 0 0 1px rgba(255,255,255,0.04)',
    }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
        <div style={{ minWidth: 0, display: 'flex', flexDirection: 'column' }}>
          <span className={isLoading ? 'animate-pulse' : ''} style={{
            fontFamily: 'var(--font-sans)', fontSize: 'calc(46px * var(--primary-ui-scale, var(--ui-scale, 1)))', fontWeight: 700, color: 'var(--text-primary)',
            lineHeight: 1, letterSpacing: '-0.02em', fontFeatureSettings: '"tnum"',
          }}>
            {displayTemp}°
          </span>
          {(widget.city ?? '').trim() && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginTop: compactForScale ? 5 : 8 }}>
              <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke={ink(70)} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 21s7-6.5 7-12a7 7 0 0 0-14 0c0 5.5 7 12 7 12z" /><circle cx="12" cy="9" r="2.5" />
              </svg>
              <span style={{
                fontFamily: 'var(--font-sans)', fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 500, color: ink(75),
                overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
              }}>
                {widget.city}
              </span>
            </div>
          )}
        </div>
        {!isLoading && (
          <div style={{ flexShrink: 0, filter: mode === 'light' ? 'drop-shadow(0 2px 4px rgba(0, 0, 0, 0.22))' : undefined }}>
            <WeatherConditionIcon condition={widget.condition} isDay={isDay} />
          </div>
        )}
      </div>
      {!isLoading && (
        <span style={{
          marginTop: 'auto', paddingTop: compactForScale ? 8 : 14,
          fontSize: 'calc(12px * var(--ui-scale, 1))', color: ink(65),
          lineHeight: 1.35, maxWidth: compactForScale ? '100%' : '75%', fontFamily: 'var(--font-sans)',
        }}>
          {WEATHER_TREND_TEXT[widget.temp_trend ?? 'same']}
        </span>
      )}
      {widget.forecast && widget.forecast.length > 0 && (
        <div style={{ display: 'flex', gap: 6, marginTop: compactForScale ? 6 : 10, minWidth: 0 }}>
          {widget.forecast.map(day => (
            <div key={day.label} style={{
              flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2,
              borderRadius: 10, background: ink(10),
              padding: compactForScale ? '4px 2px' : '6px 2px', minWidth: 0,
            }}>
              <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(8px * var(--ui-scale, 1))', color: ink(55), letterSpacing: '0.04em' }}>{day.label}</span>
              <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600, color: 'var(--text-primary)', fontFeatureSettings: '"tnum"' }}>{day.temp}°</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ── Text — device TextWidget.tsx: relógio gigante OU terminal ──

function TextWidgetPreview({ widget }: { widget: TextWidget }) {
  const extended = widget as TextWidget & { action?: { command?: string } }
  const label = widget.label ?? ''
  const isTimeWidget =
    extended.action?.command === 'time.display' ||
    (widget.id ?? '').includes('time') ||
    label.toLowerCase().includes('horário') ||
    label.toLowerCase().includes('hora')

  if (isTimeWidget) {
    const match = /^(\d{1,2}):(\d{2})/.exec(widget.content ?? '')
    const now = new Date()
    const hh = match ? match[1] : String(now.getHours()).padStart(2, '0')
    const mm = match ? match[2] : String(now.getMinutes()).padStart(2, '0')
    const dateStr = now.toLocaleDateString('pt-BR', { weekday: 'long', day: '2-digit', month: 'long' })
    const blue = 'var(--text-accent, var(--cpu-blue))'
    const digit: React.CSSProperties = {
      fontFamily: 'var(--font-sans)', fontSize: 'calc(48px * var(--primary-ui-scale, var(--ui-scale, 1)))', fontWeight: 600, color: 'var(--text-primary)',
      fontFeatureSettings: '"tnum"', letterSpacing: '-0.05em', lineHeight: 1,
    }
    return (
      <div className="widget-card" style={{ ...CARD, display: 'flex', flexDirection: 'column', padding: '10px 14px' }}>
        <span style={{
          color: 'var(--text-tertiary)', fontFamily: 'var(--font-sans)', fontSize: 'calc(10px * var(--ui-scale, 1))', fontWeight: 500,
          letterSpacing: '0.08em', textTransform: 'uppercase',
        }}>
          {widgetTitle('text', label)}
        </span>
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <div style={{ display: 'flex', alignItems: 'baseline' }}>
            <span style={digit}>{hh}</span>
            <span className="colon-blink" style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(42px * var(--primary-ui-scale, var(--ui-scale, 1)))', fontWeight: 300, color: blue, lineHeight: 1, margin: '0 1px' }}>:</span>
            <span style={digit}>{mm}</span>
          </div>
        </div>
        <span style={{
          textAlign: 'center', fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))',
          color: 'var(--text-disabled)', letterSpacing: '0.02em', textTransform: 'capitalize',
        }}>
          {dateStr}
        </span>
      </div>
    )
  }

  return (
    <div className="widget-card" style={{ ...CARD, display: 'flex', flexDirection: 'column', padding: '14px 16px' }}>
      <span style={{ color: 'var(--text-tertiary)', fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 500, marginBottom: 10 }}>
        {label}
      </span>
      <pre style={{
        flex: 1, margin: 0, overflow: 'hidden', whiteSpace: 'pre-wrap',
        fontFamily: 'var(--font-sans)', fontSize: 'calc(12px * var(--ui-scale, 1))', lineHeight: 1.6, color: 'var(--text-secondary)',
      }}>
        {widget.content}
      </pre>
    </div>
  )
}

// ── Slider — device SliderWidget.tsx: valor 36 central, trilho 8px verde ──

function SliderWidgetPreview({ widget }: { widget: SliderWidget }) {
  const pct = widget.max > widget.min ? ((widget.value - widget.min) / (widget.max - widget.min)) * 100 : 0
  const green = 'var(--slider-accent, var(--spotify-green))'

  return (
    <div className="widget-card" style={{ ...CARD, display: 'flex', flexDirection: 'column', padding: '10px 14px' }}>
      <span style={{ color: 'var(--text-tertiary)', fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 500, marginBottom: 4 }}>
        {widget.label}
      </span>
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <span style={{
          fontFamily: 'var(--font-sans)', fontSize: 'calc(36px * var(--primary-ui-scale, var(--ui-scale, 1)))', fontWeight: 600, color: 'var(--text-primary)',
          fontFeatureSettings: '"tnum"', letterSpacing: '-0.04em', lineHeight: 1,
        }}>
          {widget.value}
        </span>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginTop: 'auto' }}>
        <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(9px * var(--ui-scale, 1))', color: 'var(--text-disabled)' }}>{widget.min}</span>
        <div style={{ flex: 1, height: 8, borderRadius: 4, overflow: 'hidden', background: 'var(--surface-3)' }}>
          <div style={{ height: '100%', borderRadius: 4, width: `${pct}%`, background: green }} />
        </div>
        <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(9px * var(--ui-scale, 1))', color: 'var(--text-disabled)' }}>{widget.max}</span>
      </div>
    </div>
  )
}

// ── System Monitor — device SystemMonitorWidget.tsx: número gigante + acento
// por carga; variantes completa (large/tall) e compacta (medium) ──

const SYSMON_CAPS: React.CSSProperties = {
  fontFamily: 'var(--font-sans)', fontSize: 'calc(10px * var(--ui-scale, 1))', fontWeight: 600,
  letterSpacing: '0.12em', textTransform: 'uppercase', color: 'var(--text-tertiary)',
}

function SystemMonitorPreview({ widget }: { widget: SystemMonitorWidget }) {
  const cpuPct = widget.cpu_percent ?? 0
  const ramPct = widget.ram_total_mb > 0 ? (widget.ram_used_mb / widget.ram_total_mb) * 100 : 0
  const ramUsedGb = (widget.ram_used_mb / 1024).toFixed(1)
  const ramTotalGb = Math.round(widget.ram_total_mb / 1024)
  const hasDetailed = widget.net_sent_mb !== undefined

  const status = cpuPct > 85 ? 'critical' : cpuPct > 60 ? 'high' : 'normal'
  const accent = status === 'critical' ? 'var(--error)' : status === 'high' ? 'var(--timer-orange)' : 'var(--sysmon-accent, var(--ios-blue))'
  const statusText = status === 'critical' ? 'Crítico' : status === 'high' ? 'Carga alta' : null

  const size = sizeOf(widget)
  const isTall = size === 'large' || size === 'screen' || size === 'tall'

  // Gráfico com curva determinística de preview (o device usa histórico real)
  const chartW = 200
  const chartH = isTall ? 60 : 34
  const history = fakeHistory(Math.max(cpuPct, 4), 40)
  const step = chartW / (history.length - 1)
  const yOf = (v: number) => chartH - (Math.min(v, 100) / 100) * chartH * 0.86 - chartH * 0.07
  const linePath = history.map((v, i) => `${i === 0 ? 'M' : 'L'}${(i * step).toFixed(1)},${yOf(v).toFixed(1)}`).join(' ')
  const fillPath = `${linePath} L${chartW},${chartH} L0,${chartH} Z`
  const gradId = `pv-sysgrad-${widget.id}`

  const chart = (
    <svg width="100%" height={chartH} viewBox={`0 0 ${chartW} ${chartH}`} preserveAspectRatio="none" style={{ display: 'block' }}>
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" style={{ stopColor: accent, stopOpacity: 0.26 }} />
          <stop offset="100%" style={{ stopColor: accent, stopOpacity: 0 }} />
        </linearGradient>
      </defs>
      {[0.25, 0.5, 0.75].map(f => (
        <line key={f} x1="0" y1={chartH * f} x2={chartW} y2={chartH * f} stroke="rgba(255,255,255,0.04)" strokeWidth="1" />
      ))}
      <path d={fillPath} fill={`url(#${gradId})`} />
      <path d={linePath} fill="none" stroke={accent} strokeWidth="1.8" strokeLinejoin="round"
        vectorEffect="non-scaling-stroke" style={{ filter: `drop-shadow(0 0 5px ${accent})` }} />
      <circle cx={chartW} cy={yOf(history[history.length - 1])} r="2.6" fill={accent} style={{ filter: `drop-shadow(0 0 4px ${accent})` }} />
    </svg>
  )

  const bigNumber = (
    <div style={{ flexShrink: 0 }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 2 }}>
        <span style={{
          fontFamily: 'var(--font-sans)',
          fontSize: `calc(${isTall ? 50 : 34}px * var(--primary-ui-scale, var(--ui-scale, 1)))`, fontWeight: 600,
          color: 'var(--text-primary)', fontFeatureSettings: '"tnum"', letterSpacing: '-0.03em', lineHeight: 0.95,
        }}>
          {cpuPct.toFixed(1)}
        </span>
        <span style={{ fontFamily: 'var(--font-sans)', fontSize: `calc(${isTall ? 20 : 14}px * var(--ui-scale, 1))`, fontWeight: 500, color: accent }}>%</span>
      </div>
      <span style={{ ...SYSMON_CAPS, color: accent, display: 'inline-block', marginTop: 4 }}>CPU</span>
    </div>
  )

  const header = (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
      <span style={SYSMON_CAPS}>{widgetTitle('system_monitor', widget.label)}</span>
      {statusText && <span style={{ ...SYSMON_CAPS, color: accent, letterSpacing: '0.08em' }}>{statusText}</span>}
    </div>
  )

  if (!isTall) {
    return (
      <div className="widget-card" style={{
        ...CARD, border: '1px solid rgba(255,255,255,0.08)',
        display: 'flex', flexDirection: 'column', padding: '12px 16px 0',
      }}>
        {header}
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16, minHeight: 0 }}>
          {bigNumber}
          <div style={{ flex: 1, alignSelf: 'flex-end', marginRight: -16 }}>{chart}</div>
        </div>
      </div>
    )
  }

  return (
    <div className="widget-card" style={{
      ...CARD, border: '1px solid rgba(255,255,255,0.08)',
      display: 'flex', flexDirection: 'column', padding: '16px 18px 0',
    }}>
      {header}
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', marginTop: 8 }}>
        {bigNumber}
        {hasDetailed && (
          <div style={{ textAlign: 'right', paddingBottom: 4 }}>
            <div style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
              NET <span style={{ color: 'var(--text-secondary)' }}>↑{widget.net_sent_mb} ↓{widget.net_recv_mb}</span> MB
            </div>
            {widget.disk_used_gb !== undefined && (
              <div style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"', marginTop: 3 }}>
                DSK <span style={{ color: 'var(--text-secondary)' }}>{widget.disk_used_gb}/{widget.disk_total_gb}G</span>
              </div>
            )}
          </div>
        )}
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 12 }}>
        <span style={{ ...SYSMON_CAPS, width: 30, flexShrink: 0 }}>RAM</span>
        <div style={{ flex: 1, height: 5, borderRadius: 3, background: 'var(--surface-3)', position: 'relative', overflow: 'hidden' }}>
          <div style={{
            position: 'absolute', left: 0, top: 0, bottom: 0,
            width: `${Math.min(ramPct, 100)}%`, borderRadius: 3,
            background: 'linear-gradient(90deg, var(--ios-blue), var(--ios-blue-light))',
          }} />
        </div>
        <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', color: 'var(--text-secondary)', fontFeatureSettings: '"tnum"', flexShrink: 0 }}>
          {ramUsedGb}<span style={{ color: 'var(--text-disabled)' }}>/{ramTotalGb}G</span>
        </span>
      </div>
      <div style={{ flex: 1, display: 'flex', alignItems: 'flex-end', margin: '10px -18px 0', minHeight: 0 }}>
        <div style={{ width: '100%' }}>{chart}</div>
      </div>
    </div>
  )
}

// ── HTML — iframe fiel (srcDoc do device) escalado no card ──

function HtmlWidgetPreview({ widget, onEdit, currentColumns = 2, mode = 'dark' }: { widget: HtmlWidget, onEdit?: (w: HtmlWidget) => void, currentColumns?: number, mode?: 'light' | 'dark' }) {
  // Como no HtmlWidget do device: só o HTML que pinta com tokens recebe os tokens claros.
  const frameTheme = mode === 'light' && isThemeAdaptiveHtml(widget.html) ? DEVICE_THEME_TOKENS_LIGHT : undefined
  const hasConfig = !!widget._config_schema?.length
  const size = (widget.size ?? 'medium') as WidgetSize
  const colSpan = Math.min(SIZE_COL_SPAN[size] ?? 2, currentColumns)
  const w = calcWidth(colSpan, currentColumns)
  const h = SIZE_HEIGHT[size] ?? 120

  const containerRef = useRef<HTMLDivElement>(null)
  const frameRef = useRef<PreviewFrameHandle>(null)
  const [scale, setScale] = useState(1)

  // Mede antes da primeira pintura: sem isso o quadro nasce em tamanho real e só depois encolhe.
  useLayoutEffect(() => {
    const el = containerRef.current
    if (!el) return
    const measure = () => {
      const cw = el.clientWidth, ch = el.clientHeight
      if (cw > 0 && ch > 0) setScale(Math.min(cw / w, ch / h))
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [w, h])

  const widgetRef = useRef(widget)
  useEffect(() => {
    widgetRef.current = widget
  })

  // Um documento novo (HTML refeito, tamanho trocado) recebe config e estado assim que carrega,
  // ainda escondido; depois, mudanças seguem para o documento visível sem recarregá-lo.
  const syncDocument = (frameWindow: Window) => {
    const current = widgetRef.current
    if (current._config) frameWindow.postMessage({ type: 'nexus_config', config: current._config }, '*')
    frameWindow.postMessage({ type: 'nexus_state_restore', state: current._state ?? {} }, '*')
  }

  useEffect(() => {
    if (widget._config) frameRef.current?.post({ type: 'nexus_config', config: widget._config })
  }, [widget._config])

  useEffect(() => {
    frameRef.current?.post({ type: 'nexus_state_restore', state: widget._state ?? {} })
  }, [widget._state])

  return (
    <div className="widget-card" style={CARD}>
      {hasConfig && onEdit && (
        <button
          onClick={() => onEdit(widget)}
          className="absolute top-2 right-2 z-10 p-1 rounded-md transition-colors hover:bg-white/5"
          title="Configurar widget"
          style={{ color: 'var(--text-tertiary)', background: 'rgba(0,0,0,0.4)' }}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="3"/>
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
          </svg>
        </button>
      )}
      <div ref={containerRef} style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <PreviewFrame
          ref={frameRef}
          srcDoc={buildHtmlPreviewSrcDoc(widget.html, w, h, frameTheme)}
          title={widget.label ?? 'HTML Widget'}
          width={w}
          height={h}
          onFrameLoad={syncDocument}
          style={{ transform: `scale(${scale})`, transformOrigin: 'center', pointerEvents: 'none' }}
        />
      </div>
    </div>
  )
}

// ── Media Player — device MediaPlayerWidget.tsx (.media-player do index.css):
// vidro escuro, arte 90 r14, play 44 glass, progresso branco, linha de volume ──

function MediaPlayerPreview({
  widget,
  compactForScale = false,
  mode = 'dark',
}: {
  widget: MediaPlayerWidget
  compactForScale?: boolean
  mode?: 'light' | 'dark'
}) {
  const fmtTime = (s: number) => {
    if (!s || s < 0) return '0:00'
    const h = Math.floor(s / 3600)
    const m = Math.floor((s % 3600) / 60)
    const sec = Math.floor(s % 60)
    if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
    return `${m}:${String(sec).padStart(2, '0')}`
  }

  const progressPct = widget.duration_s > 0 ? Math.min((widget.position_s / widget.duration_s) * 100, 100) : 0
  const volumePct = widget.volume ?? 50
  const scaled = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
  const primary = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`
  const timeStyle: React.CSSProperties = {
    fontFamily: 'var(--font-sans)', fontSize: scaled(compactForScale ? 9.5 : 10.5),
    fontWeight: 500, color: ink(50), fontFeatureSettings: '"tnum"',
  }
  // Mesma regra do device: sem faixa não há capa (o layout pode guardar a última).
  const hasTrack = Boolean(widget.title) && widget.title !== MEDIA_IDLE_TITLE

  return (
    <div data-layout={compactForScale ? 'scaled-compact' : 'standard'} style={{
      height: '100%', position: 'relative', overflow: 'hidden',
      borderRadius: 26,
      background: 'var(--surface-1)',
      border: `1px solid ${ink(7)}`,
    }}>
      {/* Fundo blur da capa */}
      {hasTrack && widget.thumbnail_b64 && (
        <div style={{
          position: 'absolute', inset: 0, pointerEvents: 'none',
          backgroundImage: `url(data:image/jpeg;base64,${widget.thumbnail_b64})`,
          backgroundSize: 'cover', backgroundPosition: 'center',
          filter: mode === 'light' ? 'blur(44px) brightness(1.15) saturate(1.4)' : 'blur(44px) brightness(0.30) saturate(1.8)',
          transform: 'scale(1.4)',
        }} />
      )}
      {/* Véu nos tokens (= .media-scrim do device): escuro no escuro, claro no claro. */}
      <div style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        background: 'linear-gradient(180deg, color-mix(in srgb, var(--surface-1) 58%, transparent) 0%, color-mix(in srgb, var(--bg) 88%, transparent) 100%)',
      }} />

      <div style={{ position: 'relative', zIndex: 10, display: 'flex', flexDirection: 'column', height: '100%' }}>
        {/* Arte + info + controles */}
        <div style={{
          display: 'flex', gap: compactForScale ? 12 : 16,
          padding: compactForScale ? '10px 14px 4px' : '16px 16px 8px',
        }}>
          <div style={{
            width: compactForScale ? 78 : 90, height: compactForScale ? 78 : 90,
            borderRadius: 14, flexShrink: 0, overflow: 'hidden',
            display: 'flex', alignItems: 'center', justifyContent: 'center', position: 'relative',
            background: 'linear-gradient(135deg, rgba(60,50,80,0.5) 0%, rgba(30,50,30,0.5) 100%)',
            boxShadow: mode === 'light' ? '0 6px 18px rgba(0,0,0,0.14)' : '0 10px 32px rgba(0,0,0,0.55)',
            border: `1px solid ${ink(6)}`,
          }}>
            {hasTrack && widget.thumbnail_b64 ? (
              <img src={`data:image/jpeg;base64,${widget.thumbnail_b64}`} alt="" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            ) : (
              <>
                <div style={{
                  position: 'absolute', inset: 0,
                  background: `radial-gradient(circle at 30% 40%, ${ink(8)} 0%, transparent 50%), radial-gradient(circle at 70% 60%, ${ink(4)} 0%, transparent 40%)`,
                }} />
                <svg style={{ position: 'relative', zIndex: 10 }} width="28" height="28" viewBox="0 0 24 24" fill="none" stroke={ink(30)} strokeWidth="1.5">
                  <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
                </svg>
              </>
            )}
          </div>

          <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', padding: '2px 0' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0 }}>
              <span style={{
                fontFamily: 'var(--font-sans)', fontSize: primary(15), fontWeight: 600, color: 'var(--text-primary)',
                lineHeight: 1.2, letterSpacing: '-0.01em',
                overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
              }}>
                {widget.title || 'Nenhuma mídia'}
              </span>
              {widget.artist && (
                <span style={{ fontFamily: 'var(--font-sans)', fontSize: scaled(12), lineHeight: 1.15, color: ink(55), overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {widget.artist}
                </span>
              )}
              {widget.album && (
                <span style={{ fontFamily: 'var(--font-sans)', fontSize: scaled(11), lineHeight: 1.15, color: ink(28), overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {widget.album}
                </span>
              )}
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: compactForScale ? 12 : 20, marginTop: compactForScale ? 2 : 4 }}>
              <span style={{ color: ink(65), width: scaled(compactForScale ? 34 : 40), height: scaled(compactForScale ? 34 : 40), display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z" /></svg>
              </span>
              <span style={{
                width: scaled(compactForScale ? 40 : 44), height: scaled(compactForScale ? 40 : 44), borderRadius: '50%',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: ink(15), border: `1px solid ${ink(10)}`, color: 'var(--text-primary)',
              }}>
                {widget.playing ? (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1.5" /><rect x="14" y="4" width="4" height="16" rx="1.5" /></svg>
                ) : (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><polygon points="8 4 20 12 8 20" /></svg>
                )}
              </span>
              <span style={{ color: ink(65), width: scaled(compactForScale ? 34 : 40), height: scaled(compactForScale ? 34 : 40), display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z" /></svg>
              </span>
            </div>
          </div>
        </div>

        {/* Barra de progresso + tempos */}
        <div style={{ padding: compactForScale ? '0 14px' : '4px 16px 0' }}>
          <div style={{ height: compactForScale ? 20 : 24, display: 'flex', alignItems: 'center' }}>
            <div style={{ width: '100%', height: 5, borderRadius: 3, overflow: 'hidden', background: ink(12) }}>
              <div style={{ height: '100%', borderRadius: 3, width: `${progressPct}%`, background: ink(90) }} />
            </div>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 2, marginBottom: compactForScale ? 2 : 4 }}>
            <span style={timeStyle}>{fmtTime(widget.position_s)}</span>
            <span style={timeStyle}>{fmtTime(widget.duration_s)}</span>
          </div>
        </div>

        {/* Linha de volume */}
        <div style={{
          display: 'flex', alignItems: 'center', gap: compactForScale ? 8 : 10,
          padding: compactForScale ? '0 14px 8px' : '0 16px 12px',
        }}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke={ink(30)} strokeWidth="2" style={{ flexShrink: 0 }}>
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
          </svg>
          <div style={{ flex: 1, height: 5, borderRadius: 3, overflow: 'hidden', background: ink(8) }}>
            <div style={{ height: '100%', borderRadius: 3, width: `${volumePct}%`, background: ink(45) }} />
          </div>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke={ink(30)} strokeWidth="2" style={{ flexShrink: 0 }}>
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" /><path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
          </svg>
          <span style={{ fontFamily: 'var(--font-sans)', fontSize: scaled(10), minWidth: 28, textAlign: 'right', color: ink(35), fontFeatureSettings: '"tnum"' }}>
            {volumePct}%
          </span>
        </div>
      </div>
    </div>
  )
}

// ── Clock — device ClockWidget.tsx: hora mono gigante + data, sem tick do servidor ──

function ClockPreview({ widget }: { widget: ClockWidget }) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [])

  const size = sizeOf(widget)
  const single = SIZE_HEIGHT[size] === 100
  const roomy = (SIZE_HEIGHT[size] ?? 100) >= 320
  const zone = widget.timezone ? { timeZone: widget.timezone } : {}
  let time = '--:--'
  let seconds = '--'
  let date = ''
  try {
    time = new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit', hour12: widget.use_24h === false, ...zone }).format(now)
    seconds = new Intl.DateTimeFormat('pt-BR', { second: '2-digit', ...zone }).format(now)
    if (widget.show_date) {
      date = new Intl.DateTimeFormat('pt-BR', { weekday: 'short', day: '2-digit', month: 'short', ...zone })
        .format(now).replace(/\.$/, '').replace(/,/g, ' ·').toUpperCase()
    }
  } catch { /* timezone inválida — mantém placeholder */ }

  const mono: React.CSSProperties = {
    fontFamily: 'var(--font-mono)', fontWeight: 600, letterSpacing: '-0.04em',
    lineHeight: 0.95, fontFeatureSettings: '"tnum"', whiteSpace: 'nowrap',
  }
  const [hh, mm] = time.split(/[:h]/)

  return (
    <div className="widget-card" style={{
      ...CARD, display: 'flex', flexDirection: 'column',
      gap: single ? 2 : 8, padding: single ? '8px 14px' : roomy ? '16px 20px 14px' : '12px 16px',
    }}>
      <span style={{
        fontFamily: 'var(--font-sans)', fontSize: `calc(11px * var(--ui-scale, 1))`,
        fontWeight: 700, letterSpacing: '0.12em', textTransform: 'uppercase', color: 'var(--text-tertiary)',
      }}>
        {widgetTitle('clock', widget.label)}
      </span>
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: single ? 'space-between' : 'flex-start', gap: 10, minWidth: 0 }}>
        <span style={{ display: 'inline-flex', alignItems: 'baseline', gap: 1 }}>
          <span style={{ ...mono, fontSize: `calc(${single ? 46 : roomy ? 82 : 62}px * var(--primary-ui-scale, var(--ui-scale, 1)))`, color: 'var(--text-primary)' }}>{hh}</span>
          <span className="colon-blink" style={{ ...mono, fontSize: `calc(${single ? 46 : roomy ? 82 : 62}px * var(--primary-ui-scale, var(--ui-scale, 1)))`, color: 'var(--text-tertiary)', margin: '0 1px' }}>:</span>
          <span style={{ ...mono, fontSize: `calc(${single ? 46 : roomy ? 82 : 62}px * var(--primary-ui-scale, var(--ui-scale, 1)))`, color: 'var(--text-primary)' }}>{mm}</span>
          {widget.show_seconds && (
            <span style={{ ...mono, fontSize: `calc(${single ? 15 : roomy ? 26 : 20}px * var(--ui-scale, 1))`, fontWeight: 500, color: 'var(--accent)', marginLeft: 5 }}>{seconds}</span>
          )}
        </span>
        {date && (
          <span style={{
            fontFamily: 'var(--font-sans)', fontSize: `calc(${single ? 10 : roomy ? 13 : 11}px * var(--ui-scale, 1))`,
            fontWeight: 600, letterSpacing: '0.1em', color: single ? 'var(--text-tertiary)' : 'var(--text-secondary)',
            textAlign: single ? 'right' : 'left', lineHeight: 1.35,
          }}>
            {date}
          </span>
        )}
      </div>
    </div>
  )
}

// ── Stopwatch — device StopwatchWidget.tsx: tempo mono + centésimos + voltas ──

function StopwatchPreview({ widget }: { widget: StopwatchWidget }) {
  const size = sizeOf(widget)
  const height = SIZE_HEIGHT[size] ?? 100
  const single = height === 100
  const roomy = height >= 320

  const cs = Math.max(0, Math.floor(widget.elapsed_cs ?? 0))
  const pad = (v: number) => String(v).padStart(2, '0')
  const totalSeconds = Math.floor(cs / 100)
  const h = Math.floor(totalSeconds / 3600)
  const m = Math.floor((totalSeconds % 3600) / 60)
  const s = totalSeconds % 60
  const main = h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`
  const laps = widget.laps ?? []

  const button = (label: string, primary: boolean, key: string) => (
    <div key={key} style={{
      flex: 1, minHeight: `calc(${single ? 30 : 40}px * var(--ui-scale, 1))`, borderRadius: 12,
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      border: primary ? 'none' : '1px solid var(--border)',
      background: primary ? (widget.running ? 'var(--timer-orange)' : 'var(--accent)') : 'var(--surface-2)',
      color: primary ? '#0c0c0e' : 'var(--text-secondary)',
      fontFamily: 'var(--font-sans)', fontWeight: 700, fontSize: `calc(${single ? 11 : 12.5}px * var(--ui-scale, 1))`,
    }}>
      {label}
    </div>
  )

  return (
    <div className="widget-card" style={{
      ...CARD, display: 'flex', flexDirection: 'column', gap: single ? 4 : 8,
      padding: single ? '8px 12px' : roomy ? '16px 18px 14px' : 14,
    }}>
      <span style={{
        fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 700,
        letterSpacing: '0.12em', textTransform: 'uppercase',
        color: widget.running ? 'var(--success)' : 'var(--text-tertiary)',
      }}>
        {[widgetTitle('stopwatch', widget.label), widget.running ? 'Rodando' : 'Pausado'].filter(Boolean).join(' · ')}
      </span>
      <div style={{ flex: 1, display: 'flex', alignItems: 'flex-end', gap: 8, minWidth: 0 }}>
        <span style={{
          fontFamily: 'var(--font-mono)', fontSize: `calc(${single ? 36 : roomy ? 64 : 46}px * var(--primary-ui-scale, var(--ui-scale, 1)))`,
          fontWeight: 600, letterSpacing: '-0.035em', lineHeight: 0.95, color: 'var(--text-primary)', fontFeatureSettings: '"tnum"',
        }}>
          {main}
        </span>
        <span style={{
          fontFamily: 'var(--font-mono)', fontSize: `calc(${single ? 13 : roomy ? 22 : 17}px * var(--ui-scale, 1))`,
          fontWeight: 500, color: 'var(--text-tertiary)', fontFeatureSettings: '"tnum"', paddingBottom: 2,
        }}>
          .{pad(cs % 100)}
        </span>
      </div>
      {roomy && laps.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2, flexShrink: 0 }}>
          {laps.slice(-3).reverse().map(lap => (
            <div key={lap.index} style={{
              display: 'flex', justifyContent: 'space-between', fontFamily: 'var(--font-mono)',
              fontSize: 'calc(10px * var(--ui-scale, 1))', color: 'var(--text-tertiary)',
            }}>
              <span>#{pad(lap.index)}</span>
              <span style={{ color: 'var(--text-primary)' }}>{Math.floor(lap.total_cs / 6000)}:{pad(Math.floor((lap.total_cs / 100) % 60))}.{pad(lap.total_cs % 100)}</span>
            </div>
          ))}
        </div>
      )}
      {!single && laps.length > 0 && (
        <div style={{
          display: 'flex', justifyContent: 'space-between', flexShrink: 0,
          fontFamily: 'var(--font-mono)', fontSize: 'calc(8.5px * var(--ui-scale, 1))',
          color: 'var(--text-disabled)', letterSpacing: '0.06em',
        }}>
          <span>
            ÚLTIMA VOLTA {Math.floor((laps[laps.length - 1].total_cs ?? 0) / 6000)}:{pad(Math.floor(((laps[laps.length - 1].total_cs ?? 0) / 100) % 60))}
          </span>
          <span>{laps.length} {laps.length === 1 ? 'VOLTA' : 'VOLTAS'}</span>
        </div>
      )}
      <div style={{ display: 'flex', gap: 8, flexShrink: 0 }}>
        {button(widget.running ? 'Pausar' : 'Iniciar', true, 'toggle')}
        {!single && button('Volta', false, 'lap')}
        {!single && button('Zerar', false, 'reset')}
      </div>
    </div>
  )
}

// ── Battery — device BatteryWidget.tsx: nível + trilho calibrado + tempo ──

function BatteryPreview({ widget }: { widget: BatteryWidget }) {
  const size = sizeOf(widget)
  const height = SIZE_HEIGHT[size] ?? 100
  const single = height === 100
  const roomy = height >= 320
  const percent = Math.max(0, Math.min(100, widget.percent ?? 0))

  if (widget.present === false) {
    return (
      <div className="widget-card" style={{ ...CARD, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: single ? '8px 12px' : 14 }}>
        <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(12px * var(--ui-scale, 1))', color: 'var(--text-tertiary)' }}>
          Sem bateria
        </span>
      </div>
    )
  }

  const accent = widget.plugged ? 'var(--success)' : percent <= 15 ? 'var(--error)' : percent <= 30 ? 'var(--timer-orange)' : 'var(--success)'
  const status = widget.plugged ? 'Carregando' : percent <= 15 ? 'Crítica' : 'Na bateria'

  return (
    <div className="widget-card" style={{
      ...CARD, display: 'flex', flexDirection: 'column', gap: 8,
      padding: single ? '8px 12px' : roomy ? '16px 18px 14px' : 14,
      border: `1px solid color-mix(in srgb, ${accent} ${percent <= 15 && !widget.plugged ? 40 : 14}%, transparent)`,
    }}>
      <span style={{
        fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 700,
        letterSpacing: '0.12em', textTransform: 'uppercase', color: accent,
      }}>
        {[widgetTitle('battery', widget.label), status].filter(Boolean).join(' · ')}
      </span>
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
        <span style={{
          fontFamily: 'var(--font-mono)', fontSize: `calc(${single ? 32 : roomy ? 58 : 44}px * var(--primary-ui-scale, var(--ui-scale, 1)))`,
          fontWeight: 600, letterSpacing: '-0.035em', lineHeight: 0.95, color: 'var(--text-primary)', fontFeatureSettings: '"tnum"',
        }}>
          {Math.round(percent)}
          <span style={{ fontSize: `calc(${single ? 12 : 15}px * var(--ui-scale, 1))`, color: accent, marginLeft: 3 }}>%</span>
        </span>
      </div>
      {!single && (
        <div style={{ flexShrink: 0 }}>
          <div style={{ height: `calc(5px * var(--ui-scale, 1))`, borderRadius: 3, overflow: 'hidden', background: 'rgba(255,255,255,0.08)' }}>
            <div style={{ height: '100%', width: `${percent}%`, borderRadius: 3, background: accent, transition: 'width 600ms ease' }} />
          </div>
          <span style={{ display: 'block', marginTop: 5, fontFamily: 'var(--font-sans)', fontSize: 'calc(10.5px * var(--ui-scale, 1))', color: 'var(--text-tertiary)' }}>
            {widget.plugged
              ? 'Na tomada'
              : widget.time_left_min == null
                ? 'Tempo estimado indisponível'
                : widget.time_left_min < 60
                  ? `~${Math.round(widget.time_left_min)} min restantes`
                  : `~${Math.floor(widget.time_left_min / 60)}h${Math.round(widget.time_left_min % 60) > 0 ? ` ${Math.round(widget.time_left_min % 60)}min` : ''} restantes`}
          </span>
        </div>
      )}
    </div>
  )
}

// ── Action panel — device ActionPanelWidget.tsx: LED desenhado + botões ─────
// O estado ao vivo (LED, tempo, ações) chega ao device por action_package_state,
// fora do layout; o espelho mostra o painel em repouso: LED apagado.

function ActionPanelPreview({ widget }: { widget: ActionPanelWidget }) {
  const size = sizeOf(widget)
  const height = SIZE_HEIGHT[size] ?? 100
  const single = height === 100
  const ledSize = single ? 22 : 40
  const body = 'var(--surface-3, #2a2a30)'

  const button = (label: string, primary: boolean) => (
    <div key={label} style={{
      flex: 1, minHeight: `calc(${single ? 30 : 40}px * var(--ui-scale, 1))`, borderRadius: 12,
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      border: primary ? 'none' : '1px solid var(--border)',
      background: primary ? 'var(--accent)' : 'var(--surface-2)',
      color: primary ? '#0c0c0e' : 'var(--text-secondary)',
      fontFamily: 'var(--font-sans)', fontWeight: 700, fontSize: `calc(${single ? 11 : 12.5}px * var(--ui-scale, 1))`,
    }}>
      {label}
    </div>
  )

  return (
    <div className="widget-card" style={{
      ...CARD, display: 'flex', flexDirection: 'column', gap: single ? 4 : 8,
      padding: single ? '8px 12px' : 14,
    }}>
      <span style={{
        fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 700,
        letterSpacing: '0.12em', textTransform: 'uppercase', color: 'var(--text-tertiary)',
      }}>
        {[widgetTitle('action_panel', widget.label), 'Plugin'].filter(Boolean).join(' · ')}
      </span>
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', gap: 16, minHeight: 0 }}>
        <svg viewBox="0 0 40 60" aria-label="LED apagado" style={{
          width: `calc(${ledSize}px * var(--ui-scale, 1))`, height: `calc(${ledSize * 1.5}px * var(--ui-scale, 1))`, flexShrink: 0,
        }}>
          <path d="M8 30V16a12 12 0 0 1 24 0v14z" fill={body} stroke="rgba(255,255,255,0.18)" strokeWidth="1.2" />
          <rect x="5" y="30" width="30" height="5" rx="1.5" fill={body} stroke="rgba(255,255,255,0.18)" strokeWidth="1.2" />
          <line x1="15" y1="35" x2="15" y2="58" stroke="var(--text-tertiary)" strokeWidth="2" strokeLinecap="round" />
          <line x1="25" y1="35" x2="25" y2="52" stroke="var(--text-tertiary)" strokeWidth="2" strokeLinecap="round" />
        </svg>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4, minWidth: 0 }}>
          <span style={{
            fontFamily: 'var(--font-mono)', fontSize: `calc(${single ? 30 : 46}px * var(--primary-ui-scale, var(--ui-scale, 1)))`,
            fontWeight: 600, letterSpacing: '-0.035em', lineHeight: 0.95, color: 'var(--text-primary)',
          }}>
            Apagado
          </span>
          {!single && (
            <span style={{ fontFamily: 'var(--font-sans)', fontSize: 'calc(11px * var(--ui-scale, 1))', color: 'var(--text-secondary)' }}>
              LED apagado. Os botões vêm do plugin.
            </span>
          )}
        </div>
      </div>
      <div style={{ display: 'flex', gap: 8, flexShrink: 0 }}>
        {button('Iniciar', true)}
        {!single && button('Parar', false)}
      </div>
    </div>
  )
}
