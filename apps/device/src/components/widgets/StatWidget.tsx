import { useState } from 'react'
import type { StatWidget as StatWidgetData } from 'shared-types'
import { appendStatSample, STAT_HISTORY_LENGTH } from './statWidgetHistory'

/**
 * StatWidget — Live instrument personality.
 * Large mono value with a mini sparkline of recent history at the bottom.
 * The sparkline builds up over time from tick updates.
 */
export function StatWidget({ widget }: { widget: StatWidgetData }) {
  const isLoading = widget.value === '--'
  // Padrão: --stat-cyan (#22D3EE). Override por widget: _style: {"--stat-accent": "#..."}
  const accent = 'var(--stat-accent, var(--stat-cyan))'

  // Helper de escala para fontes/alvos guiados pelo perfil ativo (acessibilidade nativa)
  const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`

  // ── History tracking (in-memory) ──
  const [history, setHistory] = useState(() => appendStatSample([], widget.value))
  const [lastWidget, setLastWidget] = useState(widget)
  const [lastValue, setLastValue] = useState(widget.value)
  if (widget !== lastWidget || widget.value !== lastValue) {
    setLastWidget(widget)
    setLastValue(widget.value)
    setHistory(previous => appendStatSample(previous, widget.value))
  }

  // ── Sparkline SVG ──
  const sparkW = 100
  const sparkH = 14
  let sparkPath = ''
  if (history.length > 1) {
    const min = Math.min(...history)
    const max = Math.max(...history)
    const range = max - min || 1
    const step = sparkW / (STAT_HISTORY_LENGTH - 1)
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
      className="widget-card h-full border flex flex-col relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        // Orçamento vertical da célula de 100px (ROW_HEIGHT): 11+40+spark ≤ 80
        padding: '10px 14px',
        overflow: 'hidden',
      }}
    >
      {/* Header row */}
      <div className="flex items-center justify-between mb-auto">
        <span
          style={{
            color: 'var(--text-tertiary)',
            fontFamily: 'var(--font-sans)',
            fontSize: S(11),
            fontWeight: 500,
            letterSpacing: '0.02em',
          }}
        >
          {widget.label}
        </span>

        {/* Live dot — informa "dado vivo" (motion = informação) */}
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
            fontSize: S(40),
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
              fontSize: S(13),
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

      {/* Uma linha de contexto só: sparkline quando há histórico;
          timestamp apenas enquanto não há (não empilhar os dois) */}
      {history.length > 1 ? (
        <div style={{ marginTop: 4, opacity: 0.6 }}>
          <svg width="100%" height={sparkH} viewBox={`0 0 ${sparkW} ${sparkH}`} preserveAspectRatio="none">
            <path
              d={`${sparkPath} L${((history.length - 1) * sparkW / (STAT_HISTORY_LENGTH - 1)).toFixed(1)},${sparkH} L0,${sparkH} Z`}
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
      ) : widget.last_updated ? (
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: S(9),
            color: 'var(--text-disabled)',
            marginTop: 2,
            letterSpacing: '0.03em',
          }}
        >
          {widget.last_updated}
        </span>
      ) : null}
    </div>
  )
}
