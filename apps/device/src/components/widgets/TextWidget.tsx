import { useEffect, useRef, useState } from 'react'
import type { TextWidget as TextWidgetData } from 'shared-types'

type TextWidgetExtended = TextWidgetData & { action?: { command?: string } }

/**
 * TextWidget — Two personalities:
 *
 * 1. Clock mode: Statement piece. Giant typographic time with blinking colon
 *    and subtle date. Feels like a premium bedside clock.
 *
 * 2. Info mode: Terminal readout. Mono text on a dark surface with a
 *    subtle scanline hint. Feels like reading a system console.
 */
export function TextWidget({ widget }: { widget: TextWidgetExtended }) {
  const command = widget.action?.command || ''
  const widgetId = widget.id || ''
  const widgetLabel = widget.label ?? ''

  const isTimeWidget =
    command === 'time.display' ||
    widgetId.includes('time') ||
    widgetLabel.toLowerCase().includes('horário') ||
    widgetLabel.toLowerCase().includes('hora')

  const [dynamicContent, setDynamicContent] = useState<string | null>(() => {
    if (isTimeWidget) return new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
    return null
  })

  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    if (isTimeWidget) {
      const update = () =>
        setDynamicContent(new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }))
      intervalRef.current = setInterval(update, 1000)
      return () => { if (intervalRef.current) clearInterval(intervalRef.current) }
    }
  }, [isTimeWidget])

  const content = dynamicContent ?? widget.content

  // Helper de escala
  const S = (px: number | string) => typeof px === 'number' ? `calc(${px}px * var(--ui-scale, 1))` : px
  const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`

  // ── Clock: Premium bedside clock ──────────────────────────
  if (isTimeWidget) {
    const [hh, mm] = (content ?? '').split(':')
    const now = new Date()
    const dateStr = now.toLocaleDateString('pt-BR', {
      weekday: 'long', day: '2-digit', month: 'long',
    })
    const blue = 'var(--text-accent, var(--cpu-blue))'

    return (
      <div
        className="widget-card border flex flex-col h-full relative"
        style={{
          background: 'var(--surface-1)',
          borderColor: 'rgba(255,255,255,0.07)',
          // Orçamento da célula de 100px: label 12 + hora 48 + data 14 ≤ 80
          padding: '10px 14px',
          overflow: 'hidden',
        }}
      >
        {/* Label */}
        <span
          style={{
            color: 'var(--text-tertiary)',
            fontFamily: 'var(--font-sans)',
            fontSize: S(10),
            fontWeight: 500,
            letterSpacing: '0.08em',
            textTransform: 'uppercase',
          }}
        >
          {widgetLabel || 'Horário'}
        </span>

        {/* Giant time — o widget mais "glance" de todos */}
        <div className="flex-1 flex items-center justify-center">
          <div className="flex items-baseline">
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: P(48),
                fontWeight: 600,
                color: 'var(--text-primary)',
                fontFeatureSettings: '"tnum"',
                letterSpacing: '-0.05em',
                lineHeight: 1,
              }}
            >
              {hh}
            </span>
            <span
              className="colon-blink"
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: P(42),
                fontWeight: 300,
                color: blue,
                lineHeight: 1,
                margin: '0 1px',
              }}
            >
              :
            </span>
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: P(48),
                fontWeight: 600,
                color: 'var(--text-primary)',
                fontFeatureSettings: '"tnum"',
                letterSpacing: '-0.05em',
                lineHeight: 1,
              }}
            >
              {mm}
            </span>
          </div>
        </div>

        {/* Date — capitalize first letter */}
        <span
          className="text-center"
          style={{
            fontFamily: 'var(--font-sans)',
            fontSize: S(11),
            color: 'var(--text-disabled)',
            letterSpacing: '0.02em',
            textTransform: 'capitalize',
          }}
        >
          {dateStr}
        </span>
      </div>
    )
  }

  // ── Info: Terminal readout ─────────────────────────────────
  return (
    <div
      className="widget-card border flex flex-col h-full relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        padding: '14px 16px',
      }}
    >
      {/* Header */}
      <div className="flex items-center gap-2 mb-2.5">
        <span
          style={{
            color: 'var(--text-tertiary)',
            fontFamily: 'var(--font-sans)',
            fontSize: S(11),
            fontWeight: 500,
          }}
        >
          {widgetLabel}
        </span>
      </div>

      <pre
        className="flex-1 leading-relaxed whitespace-pre-wrap nexus-scroll"
        style={{
          fontFamily: 'var(--font-mono)',
          fontSize: S(12),
          color: 'var(--text-secondary)',
          margin: 0,
          overflow: 'auto',
        }}
      >
        {content}
      </pre>
    </div>
  )
}
