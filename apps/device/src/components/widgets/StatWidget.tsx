import { useState } from 'react'
import type { StatWidget as StatWidgetData } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { LiveDot, Nameplate, Readout } from './InstrumentParts'
import { S, getWidgetForm } from './widgetForm'

const HISTORY_LENGTH = 20

function fmt(v: number): string {
  if (!Number.isFinite(v)) return '––'
  if (Math.abs(v) >= 100) return v.toFixed(0)
  return v.toFixed(1)
}

/**
 * StatWidget — instrumento de leitura contínua.
 *
 * O valor mudou; a leitura sobe (readout-swap), o histórico vira sparkline e os
 * limites MÍN/MÁX aparecem quando o card tem altura. O timestamp vive no
 * nameplate — nunca empilhado com o gráfico.
 */
export function StatWidget({ widget }: { widget: StatWidgetData }) {
  const form = getWidgetForm(widget)
  const isLoading = widget.value === '--'
  // Padrão: acento do sistema (azul iOS). Override: _style {"--stat-accent": "#..."}
  const accent = 'var(--stat-accent, var(--accent))'

  // ── History tracking (in-memory) ──
  const numericValue = parseFloat(widget.value)
  const [history, setHistory] = useState<number[]>([])
  const lastSample = history[history.length - 1]
  if (!isNaN(numericValue) && numericValue !== lastSample) {
    setHistory([...history, numericValue].slice(-HISTORY_LENGTH))
  }

  const min = history.length > 1 ? Math.min(...history) : NaN
  const max = history.length > 1 ? Math.max(...history) : NaN

  // ── Sparkline SVG (histórico in-memory) ──
  const sparkW = 100
  const sparkH = form.roomy ? 34 : form.single ? 14 : 24
  let sparkPath = ''
  if (history.length > 1) {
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

  const sparkline = (
    <svg
      width="100%"
      height={sparkH}
      viewBox={`0 0 ${sparkW} ${sparkH}`}
      preserveAspectRatio="none"
      style={{ display: 'block', opacity: 0.75 }}
    >
      <path
        d={`${sparkPath} L${(((history.length - 1) * sparkW) / (HISTORY_LENGTH - 1)).toFixed(1)},${sparkH} L0,${sparkH} Z`}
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
  )

  // Em cards de 1 linha e largos, o histórico vive AO LADO da leitura; nos
  // demais ele ancora o rodapé do card.
  const inlineSpark = form.single && form.wide && history.length > 1

  return (
    <div
      className="widget-card h-full border flex flex-col relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        padding: form.roomy ? '14px 18px 12px' : '10px 14px',
        overflow: 'hidden',
      }}
    >
      <Nameplate
        label={widgetTitle('stat', widget.label)}
        meta={
          isLoading ? (
            'aguardando'
          ) : (
            <>
              <LiveDot color={accent} />
              {widget.last_updated && <span>{widget.last_updated}</span>}
            </>
          )
        }
        metaColor={isLoading ? 'var(--text-disabled)' : undefined}
      />

      {/* Leitura principal — trunca com ellipsis se o valor vier longo demais */}
      <div
        className="flex-1 flex"
        style={{
          minWidth: 0,
          marginTop: form.single ? 2 : 8,
          alignItems: form.roomy || form.single ? 'center' : 'flex-end',
          gap: 16,
        }}
      >
        <Readout
          value={widget.value}
          unit={widget.unit}
          valueSize={form.single ? (form.narrow ? 34 : 38) : form.roomy ? 58 : 46}
          unitSize={form.single ? 12 : 15}
          accent={accent}
          loading={isLoading}
          title={widget.value}
        />
        {inlineSpark && (
          <div style={{ flex: 1, minWidth: 0 }}>{sparkline}</div>
        )}
      </div>

      {/* Linha de contexto: sparkline; em cards com altura, limites MÍN/MÁX */}
      {history.length > 1 && !inlineSpark && (
        <div style={{ marginTop: form.roomy ? 8 : 4, flexShrink: 0 }}>
          {sparkline}
          {!form.single && (
            <div
              className="flex items-center justify-between"
              style={{
                marginTop: 5,
                fontFamily: 'var(--font-mono)',
                fontSize: S(9),
                color: 'var(--text-disabled)',
                letterSpacing: '0.06em',
              }}
            >
              <span>MÍN {fmt(min)}</span>
              <span style={{ color: 'var(--text-tertiary)' }}>{history.length}/{HISTORY_LENGTH} amostras</span>
              <span>MÁX {fmt(max)}</span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
