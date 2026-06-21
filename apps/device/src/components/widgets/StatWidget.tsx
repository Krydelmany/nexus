import { useEffect, useRef } from 'react'
import type { StatWidget as StatWidgetData } from 'shared-types'

const HISTORY_LENGTH = 20

/**
 * StatWidget — Live instrument personality.
 * Large mono value with a mini sparkline of recent history at the bottom.
 * The sparkline builds up over time from tick updates.
 */
export function StatWidget({ widget }: { widget: StatWidgetData }) {
  const isLoading = widget.value === '--'
  // Padrão: --stat-cyan (#22D3EE). Override por widget: _style: {"--stat-accent": "#..."}
  const accent = 'var(--stat-accent, var(--stat-cyan))'

  // ── History tracking (in-memory) ──
  const historyRef = useRef<number[]>([])

  useEffect(() => {
    const num = parseFloat(widget.value)
    if (!isNaN(num)) {
      const h = historyRef.current
      h.push(num)
      if (h.length > HISTORY_LENGTH) h.shift()
    }
  }, [widget.value])

  const history = historyRef.current

  // ── Sparkline SVG ──
  const sparkW = 100
  const sparkH = 22
  let sparkPath = ''
  if (history.length > 1) {
    const min = Math.min(...history)
    const max = Math.max(...history)
    const range = max - min || 1
    const step = sparkW / (HISTORY_LENGTH - 1)
    sparkPath = history
      .map((v, i) => {
        const x = i * step
        const y = sparkH - ((v - min) / range) * sparkH * 0.85 - sparkH * 0.075
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`
      })
      .join(' ')
  }

  return (
    <div
      className="widget-card h-full rounded-[16px] border flex flex-col relative"
      style={{
        background: `
          linear-gradient(170deg,
            color-mix(in srgb, ${accent} 4%, transparent) 0%,
            var(--surface-1) 40%,
            rgba(17, 17, 19, 0.97) 100%
          )
        `,
        borderColor: `color-mix(in srgb, ${accent} 10%, transparent)`,
        padding: '14px 16px',
      }}
    >
      {/* Ambient top-edge glow line */}
      <div
        className="ambient-glow"
        style={{
          position: 'absolute',
          top: 0, left: '15%', right: '15%',
          height: 1,
          background: `linear-gradient(90deg, transparent, ${accent}, transparent)`,
          borderRadius: 1,
        }}
      />

      {/* Header row */}
      <div className="flex items-center justify-between mb-auto">
        <div className="flex items-center gap-2">
          <svg
            width="13" height="13" viewBox="0 0 24 24"
            fill="none" stroke={accent} strokeWidth="2.2"
            strokeLinecap="round" strokeLinejoin="round"
            style={{ flexShrink: 0 }}
          >
            <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
          </svg>
          <span
            style={{
              color: 'var(--text-tertiary)',
              fontFamily: 'var(--font-sans)',
              fontSize: 11,
              fontWeight: 500,
              letterSpacing: '0.02em',
            }}
          >
            {widget.label}
          </span>
        </div>

        {/* Live dot */}
        <span
          className="indicator-breathe"
          style={{
            width: 5, height: 5,
            borderRadius: '50%',
            background: accent,
            boxShadow: `0 0 6px ${accent}`,
          }}
        />
      </div>

      {/* Main value — trunca com ellipsis se o valor vier longo demais (defesa
          passiva: a IA às vezes gera value gigante; melhor cortar com … do que
          estourar a largura do card e quebrar o layout) */}
      <div className="flex items-baseline gap-2 mt-auto" style={{ minWidth: 0 }}>
        <span
          className={isLoading ? 'animate-pulse' : ''}
          title={widget.value}
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: 32,
            fontWeight: 600,
            color: isLoading ? 'var(--text-disabled)' : 'var(--text-primary)',
            fontFeatureSettings: '"tnum"',
            letterSpacing: '-0.04em',
            lineHeight: 1,
            minWidth: 0,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
          }}
        >
          {widget.value}
        </span>
        {widget.unit && !isLoading && (
          <span
            style={{
              fontFamily: 'var(--font-mono)',
              fontSize: 13,
              fontWeight: 500,
              color: accent,
              opacity: 0.7,
              letterSpacing: '0.02em',
              flexShrink: 0,
            }}
          >
            {widget.unit}
          </span>
        )}
      </div>

      {/* Mini sparkline at bottom */}
      {history.length > 1 && (
        <div style={{ marginTop: 6, opacity: 0.6 }}>
          <svg width="100%" height={sparkH} viewBox={`0 0 ${sparkW} ${sparkH}`} preserveAspectRatio="none">
            <path
              d={`${sparkPath} L${((history.length - 1) * sparkW / (HISTORY_LENGTH - 1)).toFixed(1)},${sparkH} L0,${sparkH} Z`}
              fill={accent}
              opacity="0.1"
            />
            <path
              d={sparkPath}
              fill="none"
              stroke={accent}
              strokeWidth="1.5"
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
        </div>
      )}

      {/* Timestamp */}
      {widget.last_updated && (
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: 9,
            color: 'var(--text-disabled)',
            marginTop: 2,
            letterSpacing: '0.03em',
          }}
        >
          {widget.last_updated}
        </span>
      )}
    </div>
  )
}
