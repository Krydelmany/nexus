import { useEffect, useRef, useState } from 'react'
import type { Widget, TimerWidget, StatWidget, TextWidget, SliderWidget, MediaPlayerWidget, HtmlWidget, SystemMonitorWidget, PomodoroWidget, ButtonGridWidget, ReminderWidget, WidgetSize, WeatherWidget, WeatherCondition } from 'shared-types'
import { SIZE_HEIGHT, SIZE_COL_SPAN, calcWidth, buildHtmlPreviewSrcDoc } from '../../utils/htmlWidgetPreview'

export function DeviceWidget({ widget, onEditConfig, currentColumns = 2 }: { widget: Widget, onEditConfig?: (widget: HtmlWidget) => void, currentColumns?: number }) {
  switch (widget.type) {
    case 'timer':
      return <TimerWidgetPreview widget={widget} />
    case 'pomodoro':
      return <PomodoroWidgetPreview widget={widget} />
    case 'stat':
      return <StatWidgetPreview widget={widget} />
    case 'weather':
      return <WeatherPreview widget={widget} />
    case 'text':
      return <SystemStatsPreview widget={widget} />
    case 'slider':
      return <SliderWidgetPreview widget={widget} />
    case 'media_player':
      return <MediaPlayerPreview widget={widget} />
    case 'button_grid':
      return <ButtonGridPreview widget={widget} />
    case 'reminder':
      return <ReminderPreview widget={widget} />
    case 'html':
      return <HtmlWidgetPreview widget={widget} onEdit={onEditConfig} currentColumns={currentColumns} />
    case 'system_monitor':
      return <SystemMonitorPreview widget={widget} />
    default:
      return (
        <div className="rounded-xl p-3 border" style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.04)' }}>
          <span className="text-[11px]" style={{ color: 'var(--text-tertiary)' }}>{widget.label || widget.type}</span>
        </div>
      )
  }
}

function ButtonGridPreview({ widget }: { widget: ButtonGridWidget }) {
  const buttons = widget.buttons ?? []
  const columns = widget.columns ?? (buttons.length <= 4 ? 2 : buttons.length <= 9 ? 3 : 4)
  return (
    <div className="widget-card rounded-xl p-2 border h-full overflow-hidden"
      style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div style={{
        display: 'grid', height: '100%', gap: 8,
        gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
        gridAutoRows: 'minmax(0, 1fr)',
      }}>
        {buttons.map((b, i) => {
          const accentColor = b.accent || 'var(--accent)'
          return (
            <div key={i} style={{
              display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 4,
              padding: 8, borderRadius: 14, minWidth: 0, overflow: 'hidden', textAlign: 'center',
              background: 'var(--surface-1)',
              border: `2px solid ${accentColor}`,
            }}>
              {b.icon && <span style={{ fontSize: 15, lineHeight: 1 }}>{b.icon}</span>}
              <span style={{
                color: 'var(--text-primary)', fontSize: 10, fontWeight: 700,
                whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '100%',
              }}>
                {b.label}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function ReminderPreview({ widget }: { widget: ReminderWidget }) {
  const accent = widget.done ? 'var(--success)' : widget.due ? 'var(--timer-orange)' : 'var(--stat-cyan)'
  const state = widget.done ? '✓ Feito hoje' : widget.due ? 'HORA DE FAZER' : `Agendado · ${widget.time}`
  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col h-full justify-between overflow-hidden"
      style={{ background: 'var(--surface-1)', borderColor: `color-mix(in srgb, ${accent} 20%, transparent)` }}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
          <span style={{ fontSize: 18, lineHeight: 1 }}>⏰</span>
          <span style={{ fontFamily: 'var(--font-sans)', fontWeight: 700, fontSize: 15, color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {widget.title}
          </span>
        </div>
        <span style={{ fontFamily: 'var(--font-mono)', fontSize: 10, letterSpacing: '0.06em', textTransform: 'uppercase', color: accent, fontWeight: 600 }}>
          {state}
        </span>
      </div>
      <div style={{
        marginTop: 10, padding: '8px 0', borderRadius: 8, textAlign: 'center',
        fontFamily: 'var(--font-sans)', fontSize: 12, fontWeight: 700,
        background: widget.done ? 'transparent' : accent,
        color: widget.done ? 'var(--text-tertiary)' : '#0c0c0e',
        border: widget.done ? '1px solid var(--border)' : 'none',
      }}>
        {widget.done ? 'Desmarcar' : 'Marcar como feito'}
      </div>
    </div>
  )
}

function TimerWidgetPreview({ widget }: { widget: TimerWidget }) {
  const circumference = 2 * Math.PI * 34
  const pct = widget.duration > 0 ? widget.remaining / widget.duration : 0
  const offset = circumference * (1 - pct)
  const mins = Math.floor((widget.remaining || 0) / 60)
  const secs = (widget.remaining || 0) % 60

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col h-full overflow-hidden"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(245, 158, 11, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-1">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--timer-orange)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="9" /><polyline points="12 7 12 12 15 15" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label || 'Timer'}</span>
      </div>
      <div className="flex-1 flex flex-col items-center justify-center gap-1.5">
        <div className="relative w-20 h-20 flex items-center justify-center">
          <svg className="timer-ring w-20 h-20" viewBox="0 0 80 80">
            <circle cx="40" cy="40" r="34" fill="none" stroke="var(--surface-3)" strokeWidth="3" />
            <circle className="timer-arc" cx="40" cy="40" r="34" fill="none" stroke="var(--timer-orange)" strokeWidth="3" strokeLinecap="round"
              strokeDasharray={circumference} strokeDashoffset={offset} transform="rotate(-90 40 40)" />
          </svg>
          <span className="absolute text-base font-medium" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)', fontFeatureSettings: '"tnum"' }}>
            {String(mins).padStart(2, '0')}:{String(secs).padStart(2, '0')}
          </span>
        </div>
        <span className="text-[10px] font-medium uppercase tracking-widest" style={{ color: widget.running ? 'var(--timer-orange)' : 'var(--text-disabled)' }}>
          {widget.running ? 'Em progresso' : 'Pausado'}
        </span>
      </div>
    </div>
  )
}

function PomodoroWidgetPreview({ widget }: { widget: PomodoroWidget }) {
  const PHASE_COLOR: Record<string, string> = {
    focus:       'var(--timer-orange)',
    short_break: 'var(--success)',
    long_break:  'var(--stat-cyan)',
  }
  const PHASE_LABEL: Record<string, string> = {
    focus: 'FOCO', short_break: 'PAUSA CURTA', long_break: 'PAUSA LONGA',
  }
  const color = PHASE_COLOR[widget.phase] ?? 'var(--timer-orange)'
  const total_dur = widget.phase === 'focus' ? widget.work_duration
    : widget.phase === 'short_break' ? widget.short_break_duration
    : widget.long_break_duration
  const pct = total_dur > 0 ? widget.remaining / total_dur : 0
  const circ = 2 * Math.PI * 28
  const offset = circ * (1 - pct)
  const mins = Math.floor((widget.remaining || 0) / 60)
  const secs = (widget.remaining || 0) % 60
  const cap = Math.min(widget.total_sessions, 6)

  return (
    <div className="widget-card rounded-xl p-3 border flex flex-col h-full overflow-hidden"
      style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.04)' }}>
      {/* Header */}
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-[10px] font-medium" style={{ color: 'var(--text-tertiary)' }}>
          {widget.label || 'Pomodoro'}
        </span>
        <div className="flex gap-0.5">
          {Array.from({ length: cap }, (_, i) => (
            <div key={i} style={{
              width: 4, height: 4, borderRadius: '50%',
              background: i < widget.sessions_completed ? color : 'var(--surface-3)',
            }} />
          ))}
        </div>
      </div>
      {/* Ring */}
      <div className="flex-1 flex flex-col items-center justify-center gap-1">
        <div className="relative flex items-center justify-center" style={{ width: 72, height: 72 }}>
          <svg className="timer-ring" width="72" height="72" viewBox="0 0 72 72" style={{ position: 'absolute' }}>
            <circle cx="36" cy="36" r="28" fill="none" stroke="var(--surface-3)" strokeWidth="3" />
            <circle className="timer-arc" cx="36" cy="36" r="28" fill="none" stroke={color} strokeWidth="3"
              strokeLinecap="round" strokeDasharray={circ} strokeDashoffset={offset} transform="rotate(-90 36 36)" />
          </svg>
          <span className="relative text-sm font-semibold" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)', fontFeatureSettings: '"tnum"' }}>
            {String(mins).padStart(2, '0')}:{String(secs).padStart(2, '0')}
          </span>
        </div>
        <span className="text-[9px] font-semibold uppercase tracking-widest" style={{ color }}>
          {PHASE_LABEL[widget.phase] ?? widget.phase}
        </span>
      </div>
    </div>
  )
}

function StatWidgetPreview({ widget }: { widget: StatWidget }) {
  const isLoading = widget.value === '--'

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col h-full relative overflow-hidden"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(34, 211, 238, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="absolute top-2.5 right-3">
        <span className="relative flex h-1.5 w-1.5">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75" />
          <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-cyan-500" />
        </span>
      </div>
      <div className="flex items-center gap-1.5 mb-1">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--stat-cyan)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label}</span>
      </div>
      <div className="flex-1 flex flex-col gap-1">
        <div className="flex items-baseline gap-1">
          <span className={`text-2xl font-medium ${isLoading ? 'animate-pulse' : ''}`}
            style={{ fontFamily: 'var(--font-mono)', color: isLoading ? 'var(--text-disabled)' : 'var(--text-primary)', fontFeatureSettings: '"tnum"', letterSpacing: '-0.02em' }}>
            {widget.value}
          </span>
          {widget.unit && !isLoading && (
            <span className="text-sm" style={{ color: 'var(--text-tertiary)' }}>{widget.unit}</span>
          )}
        </div>
        {widget.last_updated && (
          <span className="text-[10px]" style={{ color: 'var(--text-disabled)' }}>Atualizado às {widget.last_updated}</span>
        )}
      </div>
    </div>
  )
}

// Céus estilo iPhone — espelha a tabela SKY do device real (WeatherWidget.tsx):
// gradientes verticais de cores de céu, nunca acento misturado com preto.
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

function weatherGradient(condition: WeatherCondition, isDay: boolean): string {
  const key = (condition === 'clear' || condition === 'clouds')
    ? `${condition}-${isDay ? 'day' : 'night'}`
    : condition
  const [top, bottom] = WEATHER_SKY[key] ?? WEATHER_SKY['clouds-day']
  return `linear-gradient(180deg, ${top} 0%, ${bottom} 100%)`
}

function weatherCloud(fill: string) {
  return <path d="M9 30a7 7 0 0 1-.7-14 9.5 9.5 0 0 1 18.3-3A7.2 7.2 0 0 1 26 30H9z" fill={fill} />
}

// Preview estático (sem animação idle — essa só existe no device real via
// keyframes de apps/device/index.css), mesma linguagem visual (ícone com
// volume/preenchido, não stroke fino).
function WeatherConditionIcon({ condition, isDay }: { condition: WeatherCondition, isDay: boolean }) {
  if (condition === 'clear') {
    return isDay ? (
      <svg width="30" height="30" viewBox="0 0 42 42" fill="none">
        <defs><radialGradient id="pv-sun" cx="40%" cy="35%" r="65%"><stop offset="0%" stopColor="#FFF3CE" /><stop offset="100%" stopColor="#FFD34D" /></radialGradient></defs>
        {Array.from({ length: 8 }).map((_, i) => (
          <rect key={i} x="19.5" y="1" width="3" height="6" rx="1.5" fill="#FFD34D" opacity="0.9" transform={`rotate(${i * 45} 21 21)`} />
        ))}
        <circle cx="21" cy="21" r="11" fill="url(#pv-sun)" />
      </svg>
    ) : (
      <svg width="30" height="30" viewBox="0 0 42 42" fill="none">
        <defs><radialGradient id="pv-moon" cx="35%" cy="30%" r="75%"><stop offset="0%" stopColor="#FFFFFF" /><stop offset="100%" stopColor="#D6D2F2" /></radialGradient></defs>
        {/* Crescente Lucide (proporção testada, espelha WeatherWidget.tsx do device) */}
        <g transform="translate(9,9) scale(1.25)">
          <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" fill="url(#pv-moon)" />
        </g>
      </svg>
    )
  }
  if (condition === 'fog') {
    return (
      <svg width="30" height="30" viewBox="0 0 42 42" fill="none">
        <rect x="6" y="14" width="30" height="4" rx="2" fill="#B8BEC9" opacity="0.7" />
        <rect x="3" y="21" width="36" height="4" rx="2" fill="#B8BEC9" />
        <rect x="9" y="28" width="24" height="4" rx="2" fill="#B8BEC9" opacity="0.7" />
      </svg>
    )
  }
  if (condition === 'clouds') {
    return (
      <svg width="30" height="30" viewBox="0 0 42 42" fill="none">
        {!isDay && <circle cx="27" cy="12" r="7" fill="#EDEAFF" opacity="0.95" />}
        {weatherCloud(isDay ? '#F2F5FA' : '#C3CBDD')}
      </svg>
    )
  }
  if (condition === 'rain') {
    return (
      <svg width="30" height="30" viewBox="0 0 42 42" fill="none">
        {weatherCloud('#DCE5F0')}
        {[13, 21, 29].map(x => <ellipse key={x} cx={x} cy="32" rx="1.6" ry="3" fill="#9CC7F5" />)}
      </svg>
    )
  }
  if (condition === 'storm') {
    return (
      <svg width="30" height="30" viewBox="0 0 42 42" fill="none">
        {weatherCloud('#C9C3E4')}
        <polygon points="24,26 18,35 22,35 19,42 30,30 25,30 27,26" fill="#FFD34D" />
      </svg>
    )
  }
  // snow
  return (
    <svg width="30" height="30" viewBox="0 0 42 42" fill="none">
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

function WeatherPreview({ widget }: { widget: WeatherWidget }) {
  const isLoading = widget.value === '--'
  const isDay = widget.is_day ?? true
  const gradient = weatherGradient(widget.condition, isDay)
  const displayTemp = isLoading ? '--' : Math.round(parseFloat(widget.value))

  return (
    <div className="rounded-[22px] p-3.5 flex flex-col h-full relative overflow-hidden"
      style={{
        background: gradient,
        boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.16), inset 0 0 0 1px rgba(255,255,255,0.04)',
      }}>
      <div className="flex items-start justify-between">
        <div className="min-w-0 flex flex-col">
          <span className={`font-bold ${isLoading ? 'animate-pulse' : ''}`}
            style={{ fontFamily: 'var(--font-mono)', fontSize: 30, color: '#fff', lineHeight: 1, letterSpacing: '-0.02em', fontFeatureSettings: '"tnum"' }}>
            {displayTemp}°
          </span>
          <div className="flex items-center gap-1 mt-1.5">
            <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.7)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 21s7-6.5 7-12a7 7 0 0 0-14 0c0 5.5 7 12 7 12z" /><circle cx="12" cy="9" r="2.5" />
            </svg>
            <span className="text-[11px] font-medium truncate" style={{ color: 'rgba(255,255,255,0.75)' }}>{widget.city || widget.label}</span>
          </div>
        </div>
        {!isLoading && <div className="shrink-0"><WeatherConditionIcon condition={widget.condition} isDay={isDay} /></div>}
      </div>
      {!isLoading && (
        <span className="mt-auto pt-2 text-[10px]" style={{ color: 'rgba(255,255,255,0.65)', lineHeight: 1.35, maxWidth: '80%' }}>
          {WEATHER_TREND_TEXT[widget.temp_trend ?? 'same']}
        </span>
      )}
      {widget.forecast && widget.forecast.length > 0 && (
        <div className="flex gap-1 mt-2">
          {widget.forecast.map(day => (
            <div key={day.label} className="flex-1 flex flex-col items-center gap-0.5 rounded-lg" style={{ background: 'rgba(255,255,255,0.1)', padding: '3px 2px' }}>
              <span className="text-[8px]" style={{ fontFamily: 'var(--font-mono)', color: 'rgba(255,255,255,0.55)' }}>{day.label}</span>
              <span className="text-[10px] font-medium" style={{ fontFamily: 'var(--font-mono)', color: '#fff' }}>{day.temp}°</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function SystemStatsPreview({ widget }: { widget: TextWidget }) {
  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col h-full overflow-hidden"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(59, 130, 246, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--cpu-blue)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="4" y="4" width="16" height="16" rx="2" /><rect x="9" y="9" width="6" height="6" />
          <line x1="9" y1="2" x2="9" y2="4" /><line x1="15" y1="2" x2="15" y2="4" />
          <line x1="9" y1="20" x2="9" y2="22" /><line x1="15" y1="20" x2="15" y2="22" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label || 'System Monitor'}</span>
      </div>
      <pre className="text-[10px] leading-relaxed whitespace-pre-wrap" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
        {widget.content}
      </pre>
    </div>
  )
}

function SystemMonitorPreview({ widget }: { widget: SystemMonitorWidget }) {
  const cyan = 'var(--stat-cyan)'
  const cpuPct = widget.cpu_percent ?? 0
  const R = 26
  const circ = 2 * Math.PI * R
  const offset = circ * (1 - cpuPct / 100)
  const ramPct = widget.ram_total_mb > 0 ? (widget.ram_used_mb / widget.ram_total_mb) * 100 : 0
  const ramUsedGb = (widget.ram_used_mb / 1024).toFixed(1)
  const ramTotalGb = (widget.ram_total_mb / 1024).toFixed(1)
  const cpuColor = cpuPct > 85 ? 'var(--error)' : cpuPct > 60 ? 'var(--timer-orange)' : cyan

  return (
    <div className="widget-card rounded-xl p-3.5 border flex items-center gap-3.5 h-full overflow-hidden"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(34, 211, 238, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      {/* CPU Gauge */}
      <div className="relative flex items-center justify-center" style={{ width: 64, height: 64, flexShrink: 0 }}>
        <svg width="64" height="64" viewBox="0 0 64 64">
          <circle cx="32" cy="32" r={R} fill="none" stroke="var(--surface-3)" strokeWidth="3" opacity="0.4" />
          <circle cx="32" cy="32" r={R} fill="none" stroke={cpuColor} strokeWidth="3" strokeLinecap="round"
            strokeDasharray={circ} strokeDashoffset={offset} transform="rotate(-90 32 32)"
            style={{ transition: 'stroke-dashoffset 1s linear, stroke 300ms ease' }} />
        </svg>
        <div className="absolute flex flex-col items-center">
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: 14, fontWeight: 600, color: 'var(--text-primary)', fontFeatureSettings: '"tnum"', lineHeight: 1 }}>
            {Math.round(cpuPct)}
          </span>
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: 8, color: cpuColor, letterSpacing: '0.05em' }}>CPU%</span>
        </div>
      </div>
      {/* Right: label + RAM */}
      <div className="flex-1 min-w-0 flex flex-col gap-1.5">
        <div className="flex items-center gap-1.5">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke={cyan} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <rect x="4" y="4" width="16" height="16" rx="2" /><rect x="9" y="9" width="6" height="6" />
            <line x1="9" y1="2" x2="9" y2="4" /><line x1="15" y1="2" x2="15" y2="4" />
          </svg>
          <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label || 'System Monitor'}</span>
          <span className="relative flex h-1.5 w-1.5 ml-auto">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75" />
            <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-cyan-500" />
          </span>
        </div>
        <div className="flex items-baseline justify-between">
          <span className="text-[10px]" style={{ color: 'var(--text-tertiary)' }}>RAM</span>
          <span className="text-[10px]" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)', fontFeatureSettings: '"tnum"' }}>
            {ramUsedGb} / {ramTotalGb} GB
          </span>
        </div>
        <div className="h-1 rounded-full overflow-hidden" style={{ background: 'var(--surface-3)' }}>
          <div className="h-full rounded-full" style={{ width: `${Math.min(ramPct, 100)}%`, background: ramPct > 85 ? 'var(--error)' : cyan, transition: 'width 1s linear' }} />
        </div>
      </div>
    </div>
  )
}

function SliderWidgetPreview({ widget }: { widget: SliderWidget }) {
  const pct = widget.max > widget.min ? ((widget.value - widget.min) / (widget.max - widget.min)) * 100 : 0

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col h-full overflow-hidden"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(29, 185, 84, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--spotify-green)" strokeWidth="1.5">
          <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label}</span>
      </div>
      <div className="flex items-center gap-2">
        <div className="flex-1 h-1 rounded-full overflow-hidden" style={{ background: 'var(--surface-3)' }}>
          <div className="h-full rounded-full" style={{ width: `${pct}%`, background: 'var(--spotify-green)' }} />
        </div>
        <span className="text-xs font-medium" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>{widget.value}</span>
      </div>
    </div>
  )
}

function HtmlWidgetPreview({ widget, onEdit, currentColumns = 2 }: { widget: HtmlWidget, onEdit?: (w: HtmlWidget) => void, currentColumns?: number }) {
  const hasConfig = !!widget._config_schema?.length
  const size = (widget.size ?? 'medium') as WidgetSize
  const colSpan = Math.min(SIZE_COL_SPAN[size] ?? 2, currentColumns)
  const w = calcWidth(colSpan, currentColumns)
  const h = SIZE_HEIGHT[size] ?? 120

  const containerRef = useRef<HTMLDivElement>(null)
  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [scale, setScale] = useState(1)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const ro = new ResizeObserver(() => {
      const cw = el.clientWidth, ch = el.clientHeight
      if (cw > 0 && ch > 0) setScale(Math.min(cw / w, ch / h))
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [w, h])

  useEffect(() => {
    if (ready && widget._config) {
      iframeRef.current?.contentWindow?.postMessage({ type: 'nexus_config', config: widget._config }, '*')
    }
  }, [ready, widget._config])

  return (
    <div className="widget-card rounded-xl border relative h-full overflow-hidden"
      style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.04)' }}>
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
        <iframe
          ref={iframeRef}
          srcDoc={buildHtmlPreviewSrcDoc(widget.html, w, h)}
          onLoad={() => setReady(true)}
          sandbox="allow-scripts"
          width={w}
          height={h}
          title={widget.label ?? 'HTML Widget'}
          style={{ border: 'none', display: 'block', flexShrink: 0, transform: `scale(${scale})`, transformOrigin: 'center', pointerEvents: 'none' }}
        />
      </div>
    </div>
  )
}

function MediaPlayerPreview({ widget }: { widget: MediaPlayerWidget }) {
  const fmtTime = (s: number) => {
    if (!s || s < 0) return '0:00'
    const h = Math.floor(s / 3600)
    const m = Math.floor((s % 3600) / 60)
    const sec = Math.floor(s % 60)
    if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
    return `${m}:${String(sec).padStart(2, '0')}`
  }

  const progressPct = widget.duration_s > 0
    ? Math.min((widget.position_s / widget.duration_s) * 100, 100)
    : 0

  const volumePct = widget.volume ?? 50

  return (
    <div className="widget-card rounded-xl border overflow-hidden group h-full flex flex-col justify-center gap-3"
      style={{ background: 'linear-gradient(135deg, var(--surface-1) 0%, rgba(29, 185, 84, 0.04) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-3.5 px-3">
        <div className="w-[72px] h-[72px] rounded-xl shrink-0 overflow-hidden flex items-center justify-center relative"
          style={{ background: 'linear-gradient(135deg, #2d1f3d 0%, #1a2a1a 50%, #1f2d1f 100%)' }}>
          {widget.thumbnail_b64 ? (
            <img src={`data:image/jpeg;base64,${widget.thumbnail_b64}`} alt="" className="w-full h-full object-cover" />
          ) : (
            <>
              <div className="absolute inset-0" style={{
                background: 'radial-gradient(circle at 30% 40%, rgba(29,185,84,0.3) 0%, transparent 50%), radial-gradient(circle at 70% 60%, rgba(124,110,240,0.2) 0%, transparent 40%), radial-gradient(circle at 50% 80%, rgba(245,158,11,0.15) 0%, transparent 45%)'
              }} />
              <svg className="relative z-10" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.5)" strokeWidth="1.5">
                <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
              </svg>
            </>
          )}
        </div>

        <div className="flex-1 min-w-0 flex flex-col gap-0.5">
          <div className="flex items-center gap-1.5 mb-0.5">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--spotify-green)" strokeWidth="2">
              <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
            </svg>
            <span className="text-[10px] font-medium" style={{ color: 'var(--text-tertiary)' }}>MEDIA</span>
            <span className="relative flex h-1.5 w-1.5 ml-auto">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full opacity-75" style={{ background: widget.playing ? 'var(--spotify-green)' : 'var(--text-disabled)' }} />
              <span className="relative inline-flex rounded-full h-1.5 w-1.5" style={{ background: widget.playing ? 'var(--spotify-green)' : 'var(--text-disabled)' }} />
            </span>
          </div>

          <span className="text-[13px] font-medium truncate" style={{ color: 'var(--text-primary)', lineHeight: 1.3 }}>
            {widget.title || 'Nenhuma mídia'}
          </span>
          {widget.artist && (
            <span className="text-[11px] truncate" style={{ color: 'var(--text-tertiary)' }}>{widget.artist}</span>
          )}
          {widget.album && (
            <span className="text-[10px] truncate" style={{ color: 'var(--text-disabled)' }}>{widget.album}</span>
          )}

          <div className="flex items-center gap-1.5 mt-1">
            <button className="p-1 rounded-md transition-colors hover:bg-white/5" style={{ color: 'var(--text-tertiary)' }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z" /></svg>
            </button>
            <button className="w-[30px] h-[30px] rounded-full flex items-center justify-center transition-colors hover:brightness-110"
              style={{ background: 'var(--spotify-green-dim)', color: 'var(--spotify-green)' }}>
              {widget.playing ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1" /><rect x="14" y="4" width="4" height="16" rx="1" /></svg>
              ) : (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21" /></svg>
              )}
            </button>
            <button className="p-1 rounded-md transition-colors hover:bg-white/5" style={{ color: 'var(--text-tertiary)' }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z" /></svg>
            </button>

            <div className="flex items-center gap-1.5 ml-auto">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--text-disabled)" strokeWidth="1.5">
                <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
              </svg>
              <div className="w-14 h-1 rounded-full overflow-hidden" style={{ background: 'var(--surface-3)' }}>
                <div className="h-full rounded-full" style={{ width: `${volumePct}%`, background: 'var(--text-tertiary)' }} />
              </div>
              <span className="text-[9px] w-5 text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>{volumePct}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2 px-3">
        <span className="text-[10px] w-12 text-right" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
          {fmtTime(widget.position_s)}
        </span>
        <div className="flex-1 h-[3px] rounded-full overflow-hidden relative" style={{ background: 'var(--surface-3)' }}>
          <div className="h-full rounded-full transition-[width] duration-1000 linear relative" style={{ width: `${progressPct}%`, background: 'var(--spotify-green)' }}>
            <span className="absolute right-[-3px] top-1/2 -translate-y-1/2 w-[7px] h-[7px] rounded-full opacity-0 group-hover:opacity-100 transition-opacity" style={{ background: 'var(--spotify-green)' }} />
          </div>
        </div>
        <span className="text-[10px] w-12" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
          {fmtTime(widget.duration_s)}
        </span>
      </div>
    </div>
  )
}