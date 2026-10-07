import type { CSSProperties, ReactNode } from 'react'
import { P, S } from './widgetForm'

/**
 * InstrumentParts — vocabulário visual comum dos widgets NATIVOS.
 *
 * Direção: "instrumento modular de precisão". Todo card nativo é um painel de
 * medição com a mesma anatomia:
 *
 *   nameplate (rótulo micro-caps + tag mono de estado + fio hairline)
 *   leitura principal (mono tabular + unidade como sufixo)
 *   dados de apoio (mono terciário)
 *   trilho calibrado (marcações finas + cursor) quando existe uma grandeza 0–100
 *
 * Acento vive no CONTEÚDO (cursor, preenchimento, tag), nunca na moldura —
 * exceto o clima, cuja cor de céu é o próprio dado.
 */

// ── Nameplate ──────────────────────────────────────────────────────────────

export function Nameplate({
  label,
  meta,
  metaColor,
  rule = false,
  labelSize = 11,
}: {
  label: string
  meta?: ReactNode
  metaColor?: string
  rule?: boolean
  labelSize?: number
}) {
  // Sem rótulo e sem metadado, o nameplate NÃO existe: o card não gasta 14px
  // se apresentando por um nome que o próprio visual já diz (ver widgetTitle).
  const hasLabel = Boolean(label && label.trim())
  const hasMeta = meta !== undefined && meta !== null && meta !== ''
  if (!hasLabel && !hasMeta) return null

  return (
    <>
      <div className="instrument-nameplate">
        {hasLabel && (
          <span
            className="instrument-label"
            style={{ fontSize: S(labelSize), minWidth: 0 }}
          >
            {label}
          </span>
        )}
        {hasMeta && (
          <span
            className="instrument-meta"
            style={{ color: metaColor ?? 'var(--text-tertiary)' }}
          >
            {meta}
          </span>
        )}
      </div>
      {rule && <div className="instrument-rule" />}
    </>
  )
}

// ── Readout ────────────────────────────────────────────────────────────────

export function Readout({
  value,
  unit,
  valueSize,
  unitSize,
  accent,
  loading = false,
  title,
  weight = 600,
  letterSpacing = '-0.035em',
  scale = 'primary',
  className,
}: {
  value: string | number
  unit?: string
  valueSize: number
  unitSize?: number
  accent?: string
  loading?: boolean
  title?: string
  weight?: number
  letterSpacing?: string
  scale?: 'primary' | 'content'
  className?: string
}) {
  const size = scale === 'primary' ? P : S
  return (
    <span
      className={`instrument-readout${className ? ` ${className}` : ''}`}
      title={title}
    >
      <span
        key={loading ? '__loading' : String(value)}
        className={loading ? 'readout-loading' : 'readout-swap'}
        style={{
          fontFamily: 'var(--font-mono)',
          fontSize: size(valueSize),
          fontWeight: weight,
          color: loading ? 'var(--text-disabled)' : 'var(--text-primary)',
          fontFeatureSettings: '"tnum"',
          letterSpacing,
          lineHeight: 0.95,
          minWidth: 0,
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          whiteSpace: 'nowrap',
        }}
      >
        {loading ? '––' : value}
      </span>
      {unit && !loading && (
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: S(unitSize ?? Math.max(10, valueSize * 0.3)),
            fontWeight: 500,
            color: accent ?? 'var(--text-tertiary)',
            letterSpacing: '0.02em',
            flexShrink: 0,
          }}
        >
          {unit}
        </span>
      )}
    </span>
  )
}

// ── CalibrationRail ────────────────────────────────────────────────────────

export function CalibrationRail({
  value,
  accent = 'var(--accent)',
  height = 6,
  divisions = 10,
  majorEvery = 5,
  cursor = true,
  className,
  style,
}: {
  value: number
  accent?: string
  height?: number
  /** Nº de marcações menores ao longo do trilho (ex: 60 = escala de minutos). */
  divisions?: number
  /** Uma marcação maior a cada N menores. */
  majorEvery?: number
  cursor?: boolean
  className?: string
  style?: CSSProperties
}) {
  const pct = Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0
  const minorStep = 100 / Math.max(1, divisions)
  const majorStep = minorStep * Math.max(1, majorEvery)
  const ticks = [
    `repeating-linear-gradient(90deg, rgba(255,255,255,0.16) 0 1px, transparent 1px ${majorStep}%)`,
    `repeating-linear-gradient(90deg, rgba(255,255,255,0.06) 0 1px, transparent 1px ${minorStep}%)`,
  ].join(', ')

  return (
    <div
      className={`rail${className ? ` ${className}` : ''}`}
      style={{ height: S(height), ...style }}
      aria-hidden="true"
    >
      <div className="rail-track" />
      <div
        className="rail-fill"
        style={{
          width: `${pct}%`,
          background: `linear-gradient(90deg, color-mix(in srgb, ${accent} 70%, transparent), ${accent})`,
        }}
      />
      <div className="rail-ticks" style={{ backgroundImage: ticks }} />
      {cursor && pct > 0 && (
        <div
          className="rail-cursor"
          style={{ left: `${pct}%`, background: accent, color: accent }}
        />
      )}
    </div>
  )
}

// ── BarMeter ───────────────────────────────────────────────────────────────

export function BarMeter({
  label,
  pct,
  value,
  accent,
  labelWidth = 32,
  divisions = 20,
}: {
  label: string
  pct: number
  value?: ReactNode
  accent: string
  labelWidth?: number
  divisions?: number
}) {
  return (
    <div className="bar-meter">
      <span
        className="instrument-label bar-meter-label"
        style={{ width: S(labelWidth) }}
      >
        {label}
      </span>
      <CalibrationRail
        value={pct}
        accent={accent}
        height={5}
        divisions={divisions}
        majorEvery={5}
        cursor={false}
      />
      {value !== undefined && (
        <span className="bar-meter-value">{value}</span>
      )}
    </div>
  )
}

// ── LiveDot ────────────────────────────────────────────────────────────────

export function LiveDot({ color, size = 5 }: { color: string; size?: number }) {
  return (
    <span
      className="indicator-breathe"
      style={{
        width: size,
        height: size,
        borderRadius: '50%',
        background: color,
        boxShadow: `0 0 6px ${color}`,
        flexShrink: 0,
      }}
    />
  )
}

// ── WidgetEmpty ────────────────────────────────────────────────────────────

export function WidgetEmpty({
  title,
  hint,
  compact = false,
}: {
  title: string
  hint?: string
  compact?: boolean
}) {
  return (
    <div className="widget-empty" data-compact={compact ? 'true' : undefined}>
      <span className="widget-empty-title">{title}</span>
      {hint && <span className="widget-empty-hint">{hint}</span>}
    </div>
  )
}
