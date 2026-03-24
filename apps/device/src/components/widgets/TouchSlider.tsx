import { useRef, useState } from 'react'

export function TouchSlider({ value, trackColor, fillColor, height, knob, onChange, onChangeEnd }: {
  value: number
  trackColor?: string
  fillColor?: string
  height?: string
  knob?: boolean
  onChange: (v: number) => void
  onChangeEnd: (v: number) => void
}) {
  const barRef = useRef<HTMLDivElement>(null)
  const [dragging, setDragging] = useState(false)
  const draggingRef = useRef(false)
  const lastCommitRef = useRef(0)

  const clamp = (clientX: number) => {
    const rect = barRef.current?.getBoundingClientRect()
    if (!rect || rect.width === 0) return value
    return Math.round(Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100)))
  }

  const showKnob = knob ?? true
  const h = height ?? '6px'
  const track = trackColor ?? 'rgba(255,255,255,0.08)'
  const fill = fillColor ?? 'rgba(255,255,255,0.45)'

  return (
    <div
      ref={barRef}
      className="relative flex-1 h-8 flex items-center touch-none select-none cursor-pointer"
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId)
        draggingRef.current = true
        setDragging(true)
        onChange(clamp(e.clientX))
      }}
      onPointerMove={(e) => {
        if (!draggingRef.current) return
        const v = clamp(e.clientX)
        onChange(v)
        const now = Date.now()
        if (now - lastCommitRef.current > 200) {
          lastCommitRef.current = now
          onChangeEnd(v)
        }
      }}
      onPointerUp={(e) => {
        if (!draggingRef.current) return
        draggingRef.current = false
        setDragging(false)
        onChangeEnd(clamp(e.clientX))
      }}
    >
      <div className="w-full rounded-full overflow-hidden" style={{ background: track, height: h }}>
        <div className="h-full rounded-full" style={{
          width: `${value}%`,
          background: fill,
          transition: dragging ? 'none' : 'width 150ms ease',
        }} />
      </div>
      {showKnob && (
        <div className="absolute rounded-full -ml-[7px] pointer-events-none" style={{
          left: `${value}%`,
          width: '14px',
          height: '14px',
          background: '#fff',
          boxShadow: '0 1px 6px rgba(0,0,0,0.4)',
          transition: dragging ? 'transform 80ms ease' : 'left 150ms ease, transform 80ms ease',
          transform: dragging ? 'scale(1.3)' : 'scale(1)',
          opacity: dragging ? 1 : 0,
        }} />
      )}
    </div>
  )
}
