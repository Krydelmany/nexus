import { useEffect, useState } from 'react'
import type { TimerWidget as TimerWidgetData, ActionPayload } from 'shared-types'

export function TimerWidget({ widget, onAction }: { widget: TimerWidgetData, onAction: (a: ActionPayload) => void }) {
  // Exibe contagem local entre ticks do servidor para evitar timer congelado
  const [displayed, setDisplayed] = useState(widget.remaining ?? 0)

  // Sincroniza com o servidor quando chega nova posição
  useEffect(() => {
    setDisplayed(widget.remaining ?? 0)
  }, [widget.remaining])

  // Countdown local a cada 1s quando rodando
  useEffect(() => {
    if (!widget.running) return
    const id = setInterval(() => {
      setDisplayed(prev => Math.max(0, prev - 1))
    }, 1000)
    return () => clearInterval(id)
  }, [widget.running, widget.remaining])

  const circumference = 2 * Math.PI * 34
  const pct = widget.duration > 0 ? displayed / widget.duration : 0
  const offset = circumference * (1 - pct)
  const mins = Math.floor(displayed / 60)
  const secs = displayed % 60

  return (
    <div
      onClick={() => onAction({ command: 'timer.toggle', args: { widget_state: widget } })}
      className="widget-card h-full rounded-xl p-3.5 border flex flex-col cursor-pointer active:scale-95 transition-transform"
      style={{
        background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(245, 158, 11, 0.03) 100%)',
        borderColor: widget.running ? 'rgba(245, 158, 11, 0.15)' : 'rgba(255,255,255,0.04)',
      }}
    >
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
