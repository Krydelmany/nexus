import { useEffect, useRef, useState } from 'react'
import type { SystemMonitorWidget as SystemMonitorData, WidgetSize } from 'shared-types'
import { SKIN_TOTAL_WIDTH, SKIN_GAP, SKIN_SIZE_HEIGHT, buildSkinSrcDoc } from '../../utils/skinUtils'

const HISTORY_LENGTH = 40

/**
 * SystemMonitorWidget — Twin gauges + sparkline.
 *
 * CPU and RAM as symmetric arc gauges side by side.
 * Sparkline below for CPU trend. NET/DSK as subtle text.
 *
 * display_fields: controla quais seções são exibidas.
 *   ['cpu', 'ram', 'net', 'disk', 'sparkline'] — ausente/vazio = tudo visível
 *
 * _style: CSS variables sobrepostas (gerenciado pelo WidgetRenderer).
 *   Ex: {"--sysmon-accent": "#a855f7"} muda a cor dos gauges para roxo.
 *
 * _skin_html: skin HTML alternativo (ver SystemMonitorSkin).
 */

// ── Helpers ────────────────────────────────────────────────────────────────

function getDisplayFields(widget: SystemMonitorData): Set<string> {
  const fields = widget.display_fields
  if (!fields || fields.length === 0) {
    return new Set(['cpu', 'ram', 'net', 'disk', 'sparkline'])
  }
  return new Set(fields)
}

// ── Native widget ──────────────────────────────────────────────────────────

function SystemMonitorNative({ widget }: { widget: SystemMonitorData }) {
  // Usar variável CSS para permitir override via _style
  // Padrão: --stat-cyan (#22D3EE). Override: _style: {"--sysmon-accent": "#a855f7"}
  const accent = 'var(--sysmon-accent, var(--stat-cyan))'

  const fields = getDisplayFields(widget)
  const showCpu      = fields.has('cpu')
  const showRam      = fields.has('ram')
  const showSparkline = fields.has('sparkline')
  const showNet      = fields.has('net')
  const showDisk     = fields.has('disk')

  // ── CPU history ──
  const historyRef = useRef<number[]>([])
  useEffect(() => {
    const h = historyRef.current
    h.push(widget.cpu_percent)
    if (h.length > HISTORY_LENGTH) h.shift()
  }, [widget.cpu_percent])
  const history = historyRef.current

  const cpuPct = widget.cpu_percent ?? 0
  const ramPct = widget.ram_total_mb > 0 ? (widget.ram_used_mb / widget.ram_total_mb) * 100 : 0
  const ramUsedGb = (widget.ram_used_mb / 1024).toFixed(1)

  const hasDetailed = widget.net_sent_mb !== undefined

  // Sparkline
  const sparkW = 200
  const sparkH = 32
  let sparkPath = ''
  let sparkFillPath = ''
  if (history.length > 1) {
    const step = sparkW / (HISTORY_LENGTH - 1)
    sparkPath = history
      .map((v, i) => {
        const x = i * step
        const y = sparkH - (v / 100) * sparkH * 0.88 - sparkH * 0.06
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`
      })
      .join(' ')
    sparkFillPath = `${sparkPath} L${((history.length - 1) * step).toFixed(1)},${sparkH} L0,${sparkH} Z`
  }

  return (
    <div
      className="widget-card h-full rounded-[16px] border flex flex-col relative overflow-hidden"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'color-mix(in srgb, var(--sysmon-accent, var(--stat-cyan)) 6%, transparent)',
      }}
    >
      {/* Top glow */}
      <div
        style={{
          position: 'absolute',
          top: 0, left: '20%', right: '20%',
          height: 1,
          background: `linear-gradient(90deg, transparent, color-mix(in srgb, var(--sysmon-accent, var(--stat-cyan)) 50%, transparent), transparent)`,
          opacity: 0.5,
        }}
      />

      {/* Header */}
      <div className="flex items-center justify-between" style={{ padding: '10px 14px 0' }}>
        <div className="flex items-center gap-1.5">
          <svg
            width="10" height="10" viewBox="0 0 24 24"
            fill="none"
            stroke="var(--sysmon-accent, var(--stat-cyan))"
            strokeWidth="2"
            strokeLinecap="round" strokeLinejoin="round"
            style={{ flexShrink: 0, opacity: 0.6 }}
          >
            <rect x="4" y="4" width="16" height="16" rx="2" />
            <rect x="9" y="9" width="6" height="6" />
            <line x1="9" y1="2" x2="9" y2="4" />
            <line x1="15" y1="2" x2="15" y2="4" />
          </svg>
          <span style={{ color: 'var(--text-disabled)', fontFamily: 'var(--font-sans)', fontSize: 10, fontWeight: 500 }}>
            {widget.label || 'System'}
          </span>
        </div>
        <span
          className="indicator-breathe"
          style={{
            width: 4, height: 4, borderRadius: '50%',
            background: accent,
            boxShadow: `0 0 5px ${accent}`,
            opacity: 0.5,
          }}
        />
      </div>

      {/* ── Twin Gauges ── */}
      {(showCpu || showRam) && (
        <div
          className="flex-1 flex items-center justify-center gap-6"
          style={{ padding: '4px 14px' }}
        >
          {showCpu && <Gauge value={cpuPct} label="CPU" unit="%" accent={accent} />}
          {showRam && <Gauge value={ramPct} label="RAM" unit={`${ramUsedGb}G`} accent={accent} />}
        </div>
      )}

      {/* ── Sparkline ── */}
      {showSparkline && history.length > 1 && (
        <div style={{ padding: '0 14px 4px' }}>
          <svg
            width="100%" height={sparkH}
            viewBox={`0 0 ${sparkW} ${sparkH}`}
            preserveAspectRatio="none"
            style={{ display: 'block' }}
          >
            <path d={sparkFillPath} fill={accent} opacity="0.04" />
            <path
              d={sparkPath} fill="none" stroke={accent}
              strokeWidth="1.2" opacity="0.3"
              strokeLinejoin="round" vectorEffect="non-scaling-stroke"
            />
          </svg>
        </div>
      )}

      {/* ── Footer: NET/DSK as plain text ── */}
      {hasDetailed && (showNet || showDisk) && (
        <div
          className="flex items-center justify-center gap-4"
          style={{
            padding: '0 14px 10px',
            fontFamily: 'var(--font-mono)',
            fontSize: 9,
            color: 'var(--text-disabled)',
            fontFeatureSettings: '"tnum"',
            letterSpacing: '0.02em',
          }}
        >
          {showNet && <span>NET ↑{widget.net_sent_mb} ↓{widget.net_recv_mb}MB</span>}
          {showDisk && widget.disk_used_gb !== undefined && (
            <span>DSK {widget.disk_used_gb}/{widget.disk_total_gb}GB</span>
          )}
        </div>
      )}
    </div>
  )
}

// ── Skin component (iframe sandboxed + postMessage) ────────────────────────

function SystemMonitorSkin({ widget, effectiveCols, layoutColumns = 2 }: {
  widget: SystemMonitorData
  effectiveCols?: number
  layoutColumns?: number
}) {
  const size = (widget.size ?? 'medium') as WidgetSize
  const h = SKIN_SIZE_HEIGHT[size] ?? 120
  const colSpan = effectiveCols ?? 2
  const colWidth = (SKIN_TOTAL_WIDTH - (layoutColumns - 1) * SKIN_GAP) / layoutColumns
  const w = Math.round(colSpan * colWidth + (colSpan - 1) * SKIN_GAP)

  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [ready, setReady] = useState(false)

  const sendSysmonState = () => {
    const ram_pct = widget.ram_total_mb > 0
      ? (widget.ram_used_mb / widget.ram_total_mb) * 100
      : 0
    iframeRef.current?.contentWindow?.postMessage({
      type: 'nexus_sysmon',
      data: {
        cpu_percent: widget.cpu_percent,
        ram_used_mb: widget.ram_used_mb,
        ram_total_mb: widget.ram_total_mb,
        ram_pct,
        net_sent_mb: widget.net_sent_mb ?? null,
        net_recv_mb: widget.net_recv_mb ?? null,
        disk_used_gb: widget.disk_used_gb ?? null,
        disk_total_gb: widget.disk_total_gb ?? null,
        display_fields: widget.display_fields ?? ['cpu', 'ram', 'net', 'disk', 'sparkline'],
        ts: Date.now(),
      }
    }, '*')
  }

  useEffect(() => {
    if (ready) sendSysmonState()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, widget.cpu_percent, widget.ram_used_mb, widget.net_sent_mb, widget.disk_used_gb])

  return (
    <div style={{ width: '100%', height: h, borderRadius: 12, overflow: 'hidden', flexShrink: 0 }}>
      <iframe
        ref={iframeRef}
        srcDoc={buildSkinSrcDoc(widget._skin_html!, w, h)}
        onLoad={() => { setReady(true); sendSysmonState() }}
        sandbox="allow-scripts"
        width={w}
        height={h}
        style={{ border: 'none', display: 'block' }}
        title={widget.label ?? 'System Monitor Skin'}
      />
    </div>
  )
}

// ── Public component ────────────────────────────────────────────────────────

export function SystemMonitorWidget({
  widget,
  effectiveCols,
  layoutColumns = 2,
}: {
  widget: SystemMonitorData
  effectiveCols?: number
  layoutColumns?: number
}) {
  if (widget._skin_html) {
    return <SystemMonitorSkin widget={widget} effectiveCols={effectiveCols} layoutColumns={layoutColumns} />
  }
  return <SystemMonitorNative widget={widget} />
}

/* ─────────────────────────────────────────────────────────
   Gauge — reusable arc gauge for CPU and RAM
   ───────────────────────────────────────────────────────── */
function Gauge({ value, label, unit, accent }: { value: number; label: string; unit: string; accent: string }) {
  const R = 32
  const circ = 2 * Math.PI * R
  const offset = circ * (1 - Math.min(value, 100) / 100)

  const color =
    value > 85 ? 'var(--error)' :
    value > 60 ? 'var(--timer-orange)' :
    accent

  return (
    <div className="flex flex-col items-center gap-0.5">
      <div className="relative flex items-center justify-center" style={{ width: 80, height: 80 }}>
        <svg width="80" height="80" viewBox="0 0 80 80" style={{ position: 'absolute' }}>
          {/* Track */}
          <circle cx="40" cy="40" r={R} fill="none" stroke="var(--surface-3)" strokeWidth="3" opacity="0.25" />
          {/* Arc */}
          <circle
            cx="40" cy="40" r={R}
            fill="none" stroke={color}
            strokeWidth="3" strokeLinecap="round"
            strokeDasharray={circ} strokeDashoffset={offset}
            transform="rotate(-90 40 40)"
            style={{
              transition: 'stroke-dashoffset 1s linear, stroke 300ms ease',
              filter: `drop-shadow(0 0 2px ${color})`,
            }}
          />
        </svg>

        {/* Center */}
        <div className="relative flex flex-col items-center">
          <span
            style={{
              fontFamily: 'var(--font-mono)',
              fontSize: 20,
              fontWeight: 600,
              color: 'var(--text-primary)',
              fontFeatureSettings: '"tnum"',
              letterSpacing: '-0.03em',
              lineHeight: 1,
            }}
          >
            {Math.round(value)}
          </span>
          <span
            style={{
              fontFamily: 'var(--font-mono)',
              fontSize: 8,
              color: color,
              letterSpacing: '0.06em',
              marginTop: 2,
              opacity: 0.7,
            }}
          >
            {unit}
          </span>
        </div>
      </div>

      {/* Label below gauge */}
      <span
        style={{
          fontFamily: 'var(--font-sans)',
          fontSize: 9,
          fontWeight: 500,
          color: 'var(--text-disabled)',
          letterSpacing: '0.06em',
        }}
      >
        {label}
      </span>
    </div>
  )
}
