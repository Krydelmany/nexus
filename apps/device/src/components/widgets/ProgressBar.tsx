import { forwardRef, useImperativeHandle, useRef, useState } from 'react'

export type ProgressBarHandle = {
  setProgress: (pct: number, currentSec: number, durationSec: number) => void
}

type ProgressBarProps = {
  onSeek: (pct: number) => void
  onSeekEnd: (pct: number) => void
  trackColor?: string
  fillColor?: string
  height?: string
  compact?: boolean
  /** Marcações a cada 10% sobre o trilho — leitura de instrumento. */
  ticks?: boolean
  /** Mostra os tempos decorrido/duração abaixo do trilho (default: true). */
  times?: boolean
}

function fmtTime(s: number): string {
  if (!s || s < 0) return '0:00'
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = Math.floor(s % 60)
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
  return `${m}:${String(sec).padStart(2, '0')}`
}

// Componente de barra de progresso imperativo — projetado para ser
// atualizado via rAF sem passar por setState/re-render do React.
// O pai chama progressBarRef.current.setProgress(...) a cada frame.
export const ProgressBar = forwardRef<ProgressBarHandle, ProgressBarProps>(
  ({ onSeek, onSeekEnd, trackColor, fillColor, height, compact = false, ticks = false, times = true }, ref) => {
    const barRef = useRef<HTMLDivElement>(null)
    const fillRef = useRef<HTMLDivElement>(null)
    const knobRef = useRef<HTMLDivElement>(null)
    const timeCurrentRef = useRef<HTMLSpanElement>(null)
    const timeDurationRef = useRef<HTMLSpanElement>(null)
    const [isDragging, setIsDragging] = useState(false)
    const draggingRef = useRef(false)
    const currentPctRef = useRef(0)

    const track = trackColor ?? 'rgba(255,255,255,0.12)'
    const fill = fillColor ?? 'rgba(255,255,255,0.9)'
    const h = height ?? '5px'
    const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`

    // Handle imperativo — o rAF do pai chama isso diretamente, sem setState
    useImperativeHandle(ref, () => ({
      setProgress(pct: number, currentSec: number, durationSec: number) {
        if (draggingRef.current) return // usuário está arrastando, não sobrescreve

        currentPctRef.current = pct
        if (fillRef.current) fillRef.current.style.width = `${pct}%`
        if (knobRef.current) knobRef.current.style.left = `${pct}%`
        if (timeCurrentRef.current) timeCurrentRef.current.textContent = fmtTime(currentSec)
        if (timeDurationRef.current) timeDurationRef.current.textContent = fmtTime(durationSec)
      },
    }))

    const clampPct = (clientX: number): number => {
      const rect = barRef.current?.getBoundingClientRect()
      if (!rect || rect.width === 0) return currentPctRef.current
      return Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100))
    }

    // Durante o drag, manipula DOM direto — sem setState, sem re-render
    const applyDragPct = (pct: number) => {
      currentPctRef.current = pct
      if (fillRef.current) fillRef.current.style.width = `${pct}%`
      if (knobRef.current) knobRef.current.style.left = `${pct}%`
      onSeek(pct)
    }

    return (
      <div style={{ padding: compact ? '0 14px' : '4px 16px 0' }}>
        <div
          ref={barRef}
          className="relative flex items-center touch-none select-none cursor-pointer"
          style={{ height: compact ? 20 : 24 }}
          onPointerDown={(e) => {
            e.currentTarget.setPointerCapture(e.pointerId)
            draggingRef.current = true
            setIsDragging(true)
            applyDragPct(clampPct(e.clientX))
          }}
          onPointerMove={(e) => {
            if (!draggingRef.current) return
            applyDragPct(clampPct(e.clientX))
          }}
          onPointerUp={(e) => {
            if (!draggingRef.current) return
            draggingRef.current = false
            setIsDragging(false)
            const pct = clampPct(e.clientX)
            applyDragPct(pct)
            onSeekEnd(pct)
          }}
        >
          <div className="w-full rounded-full overflow-hidden" style={{ background: track, height: h }}>
            <div
              ref={fillRef}
              className="h-full rounded-full"
              style={{ width: '0%', background: fill }}
            />
          </div>
          {ticks && (
            <div
              aria-hidden="true"
              className="absolute inset-0 pointer-events-none"
              style={{
                backgroundImage: 'repeating-linear-gradient(90deg, color-mix(in srgb, var(--text-primary) 16%, transparent) 0 1px, transparent 1px 10%)',
              }}
            />
          )}
          <div
            ref={knobRef}
            className="absolute rounded-full -ml-[7px] pointer-events-none"
            style={{
              left: '0%',
              width: '14px',
              height: '14px',
              background: '#fff',
              boxShadow: '0 1px 6px rgba(0,0,0,0.4)',
              transform: isDragging ? 'scale(1.3)' : 'scale(1)',
              transition: 'transform 80ms ease',
              opacity: isDragging ? 1 : 0,
            }}
          />
        </div>
        {times && (
          <div
            className="flex justify-between"
            style={{ marginTop: 2, marginBottom: compact ? 2 : 4 }}
          >
            <span
              ref={timeCurrentRef}
              className="font-medium"
              style={{ fontSize: S(compact ? 9.5 : 10.5), fontFamily: 'var(--font-mono)', color: 'var(--text-tertiary)', fontFeatureSettings: '"tnum"' }}
            >
              0:00
            </span>
            <span
              ref={timeDurationRef}
              className="font-medium"
              style={{ fontSize: S(compact ? 9.5 : 10.5), fontFamily: 'var(--font-mono)', color: 'var(--text-tertiary)', fontFeatureSettings: '"tnum"' }}
            >
              0:00
            </span>
          </div>
        )}
      </div>
    )
  }
)

ProgressBar.displayName = 'ProgressBar'
