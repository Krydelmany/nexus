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
        className="widget-card rounded-[16px] border flex flex-col h-full relative"
        style={{
          background: `
            linear-gradient(170deg,
              color-mix(in srgb, ${blue} 4%, transparent) 0%,
              var(--surface-1) 30%,
              rgba(17, 17, 19, 0.98) 100%
            )
          `,
          borderColor: `color-mix(in srgb, ${blue} 10%, transparent)`,
          padding: '14px 16px',
        }}
      >
        {/* Blue glow line */}
        <div
          className="ambient-glow"
          style={{
            position: 'absolute',
            top: 0, left: '20%', right: '20%',
            height: 1,
            background: `linear-gradient(90deg, transparent, ${blue}, transparent)`,
            borderRadius: 1,
          }}
        />

        {/* Label */}
        <div className="flex items-center gap-2">
          <svg
            width="12" height="12" viewBox="0 0 24 24"
            fill="none" stroke={blue} strokeWidth="2.2"
            strokeLinecap="round" strokeLinejoin="round"
            style={{ flexShrink: 0 }}
          >
            <circle cx="12" cy="12" r="10" />
            <polyline points="12 6 12 12 16 14" />
          </svg>
          <span
            style={{
              color: 'var(--text-tertiary)',
              fontFamily: 'var(--font-sans)',
              fontSize: 10,
              fontWeight: 500,
              letterSpacing: '0.08em',
              textTransform: 'uppercase',
            }}
          >
            {widgetLabel || 'Horário'}
          </span>
        </div>

        {/* Giant time */}
        <div className="flex-1 flex items-center justify-center">
          <div className="flex items-baseline">
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: 48,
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
                fontSize: 44,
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
                fontSize: 48,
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
            fontSize: 11,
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
  const blue = 'var(--text-accent, var(--cpu-blue))'

  return (
    <div
      className="widget-card rounded-[16px] border flex flex-col h-full relative"
      style={{
        background: `
          linear-gradient(170deg,
            color-mix(in srgb, ${blue} 3%, transparent) 0%,
            var(--surface-1) 30%,
            rgba(17, 17, 19, 0.98) 100%
          )
        `,
        borderColor: `color-mix(in srgb, ${blue} 8%, transparent)`,
        padding: '14px 16px',
      }}
    >
      {/* Header */}
      <div className="flex items-center gap-2 mb-2.5">
        <svg
          width="12" height="12" viewBox="0 0 24 24"
          fill="none" stroke={blue} strokeWidth="2.2"
          strokeLinecap="round" strokeLinejoin="round"
          style={{ flexShrink: 0 }}
        >
          <rect x="4" y="4" width="16" height="16" rx="2" />
          <rect x="9" y="9" width="6" height="6" />
          <line x1="9" y1="2" x2="9" y2="4" />
          <line x1="15" y1="2" x2="15" y2="4" />
          <line x1="9" y1="20" x2="9" y2="22" />
          <line x1="15" y1="20" x2="15" y2="22" />
        </svg>
        <span
          style={{
            color: 'var(--text-tertiary)',
            fontFamily: 'var(--font-sans)',
            fontSize: 11,
            fontWeight: 500,
          }}
        >
          {widgetLabel}
        </span>
      </div>

      <pre
        className="flex-1 text-[12px] leading-relaxed whitespace-pre-wrap nexus-scroll"
        style={{
          fontFamily: 'var(--font-mono)',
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
