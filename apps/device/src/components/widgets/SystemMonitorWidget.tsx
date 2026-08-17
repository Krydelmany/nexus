import { useEffect, useRef, useState } from 'react'
import type { SystemMonitorWidget as SystemMonitorData, WidgetSize } from 'shared-types'
import { SIZE_HEIGHT, calcWidgetWidth } from 'shared-types'
import { buildSkinSrcDoc } from '../../utils/skinUtils'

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
//
// Estilo iOS técnico (referências: card de CPU do "Nexus Device Canvas" +
// identidade iOS Blue do desktop). Card flat escuro — a cor vive no conteúdo:
// número gigante, barra de RAM e gráfico com glow. Sob carga, o ACENTO muda
// (azul → âmbar → vermelho) mas o fundo nunca. Status em texto só quando há
// algo a dizer (normal = apenas o dot respirando).

// Escala de fontes guiada pelo perfil ativo (acessibilidade nativa)
const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`

const CAPS_STYLE: React.CSSProperties = {
  fontFamily: 'var(--font-sans)',
  fontSize: S(10),
  fontWeight: 600,
  letterSpacing: '0.12em',
  textTransform: 'uppercase',
  color: 'var(--text-tertiary)',
}

function SystemMonitorNative({ widget }: { widget: SystemMonitorData }) {
  const fields = getDisplayFields(widget)
  const showCpu       = fields.has('cpu')
  const showRam       = fields.has('ram')
  const showSparkline = fields.has('sparkline')
  const showNet       = fields.has('net')
  const showDisk      = fields.has('disk')

  // ── CPU history ──
  // Acumulado via setState no corpo do render (padrão React pra "derivar de prop
  // que mudou") — a guarda de igualdade evita loop e replica a semântica antiga
  // do useEffect com dep [cpu_percent]: amostras consecutivas idênticas não empilham.
  const [history, setHistory] = useState<number[]>([])
  const lastSample = history[history.length - 1]
  if (widget.cpu_percent !== undefined && widget.cpu_percent !== lastSample) {
    setHistory([...history, widget.cpu_percent].slice(-HISTORY_LENGTH))
  }

  const cpuPct = widget.cpu_percent ?? 0
  const ramPct = widget.ram_total_mb > 0 ? (widget.ram_used_mb / widget.ram_total_mb) * 100 : 0
  const ramUsedGb = (widget.ram_used_mb / 1024).toFixed(1)
  const ramTotalGb = Math.round(widget.ram_total_mb / 1024)
  const hasDetailed = widget.net_sent_mb !== undefined

  // Protagonista: CPU (RAM assume se display_fields excluir cpu)
  const mainPct = showCpu ? cpuPct : ramPct
  const mainLabel = showCpu ? 'CPU' : 'RAM'

  // Status por carga — muda o ACENTO inteiro, nunca o fundo.
  // Texto só aparece quando há algo a dizer (normal = só o dot).
  const status = mainPct > 85 ? 'critical' : mainPct > 60 ? 'high' : 'normal'
  const accent =
    status === 'critical' ? 'var(--error)' :
    status === 'high' ? 'var(--timer-orange)' :
    'var(--sysmon-accent, var(--ios-blue))'
  const statusText = status === 'critical' ? 'Crítico' : status === 'high' ? 'Carga alta' : null
  const dotColor = status === 'normal' ? 'var(--success)' : accent

  // Layout completo (RAM bar + NET/DSK) só quando o card tem 2+ linhas de altura
  const isTall = widget.size === 'large' || widget.size === 'screen' || widget.size === 'tall'

  // ── Gráfico (área com glow + gridlines técnicas) ──
  const chartW = 200
  const chartH = isTall ? 60 : 34
  let linePath = ''
  let fillPath = ''
  let endY = chartH / 2
  if (history.length > 1) {
    const step = chartW / (HISTORY_LENGTH - 1)
    const y = (v: number) => chartH - (v / 100) * chartH * 0.86 - chartH * 0.07
    linePath = history.map((v, i) => `${i === 0 ? 'M' : 'L'}${(i * step).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
    const lastX = ((history.length - 1) * step).toFixed(1)
    fillPath = `${linePath} L${lastX},${chartH} L0,${chartH} Z`
    endY = y(history[history.length - 1])
  }
  const gradId = `sysgrad-${widget.id}`

  const chart = showSparkline && history.length > 1 && (
    <svg
      width="100%" height={chartH}
      viewBox={`0 0 ${chartW} ${chartH}`}
      preserveAspectRatio="none"
      style={{ display: 'block' }}
    >
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" style={{ stopColor: accent as string, stopOpacity: 0.26 }} />
          <stop offset="100%" style={{ stopColor: accent as string, stopOpacity: 0 }} />
        </linearGradient>
      </defs>
      {[0.25, 0.5, 0.75].map(f => (
        <line key={f} x1="0" y1={chartH * f} x2={chartW} y2={chartH * f}
          stroke="rgba(255,255,255,0.04)" strokeWidth="1" />
      ))}
      <path d={fillPath} fill={`url(#${gradId})`} />
      <path
        d={linePath} fill="none" stroke={accent}
        strokeWidth="1.8" strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
        style={{ filter: `drop-shadow(0 0 5px ${accent})`, transition: 'stroke 400ms ease' }}
      />
      <circle cx={chartW} cy={endY} r="2.6" fill={accent}
        style={{ filter: `drop-shadow(0 0 4px ${accent})`, transition: 'fill 400ms ease' }} />
    </svg>
  )

  const bigNumber = (
    <div style={{ flexShrink: 0 }}>
      <div className="flex items-baseline" style={{ gap: 2 }}>
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: P(isTall ? 50 : 34),
            fontWeight: 600,
            color: 'var(--text-primary)',
            fontFeatureSettings: '"tnum"',
            letterSpacing: '-0.03em',
            lineHeight: 0.95,
          }}
        >
          {mainPct.toFixed(1)}
        </span>
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: S(isTall ? 20 : 14),
            fontWeight: 500,
            color: accent,
            transition: 'color 400ms ease',
          }}
        >
          %
        </span>
      </div>
      <span style={{ ...CAPS_STYLE, color: accent, transition: 'color 400ms ease', display: 'inline-block', marginTop: 4 }}>
        {mainLabel}
      </span>
    </div>
  )

  const header = (
    <div className="flex items-center justify-between">
      <span style={CAPS_STYLE}>{widget.label || 'Sistema'}</span>
      <div className="flex items-center" style={{ gap: 6 }}>
        <span
          className="indicator-breathe"
          style={{
            width: 6, height: 6, borderRadius: '50%',
            background: dotColor,
            boxShadow: `0 0 6px ${dotColor}`,
            transition: 'background 400ms ease',
          }}
        />
        {statusText && (
          <span style={{ ...CAPS_STYLE, color: accent, letterSpacing: '0.08em' }}>{statusText}</span>
        )}
      </div>
    </div>
  )

  // ── Compacto (medium 2×1): número à esquerda, gráfico à direita ──
  if (!isTall) {
    return (
      <div
        className="widget-card h-full rounded-[26px] border flex flex-col"
        style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.08)', padding: '12px 16px 0' }}
      >
        {header}
        <div className="flex-1 flex items-center justify-between" style={{ gap: 16 }}>
          {bigNumber}
          <div style={{ flex: 1, alignSelf: 'flex-end', marginRight: -16 }}>{chart}</div>
        </div>
      </div>
    )
  }

  // ── Completo (large/tall): número + NET/DSK, barra de RAM, gráfico full-bleed ──
  return (
    <div
      className="widget-card h-full rounded-[26px] border flex flex-col"
      style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.08)', padding: '16px 18px 0' }}
    >
      {header}

      <div className="flex items-end justify-between" style={{ marginTop: 8 }}>
        {bigNumber}
        {hasDetailed && (showNet || showDisk) && (
          <div style={{ textAlign: 'right', paddingBottom: 4 }}>
            {showNet && (
              <div style={{ fontFamily: 'var(--font-mono)', fontSize: S(11), color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"' }}>
                NET <span style={{ color: 'var(--text-secondary)' }}>↑{widget.net_sent_mb} ↓{widget.net_recv_mb}</span> MB
              </div>
            )}
            {showDisk && widget.disk_used_gb !== undefined && (
              <div style={{ fontFamily: 'var(--font-mono)', fontSize: S(11), color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"', marginTop: 3 }}>
                DSK <span style={{ color: 'var(--text-secondary)' }}>{widget.disk_used_gb}/{widget.disk_total_gb}G</span>
              </div>
            )}
          </div>
        )}
      </div>

      {showRam && showCpu && (
        <div className="flex items-center" style={{ gap: 10, marginTop: 12 }}>
          <span style={{ ...CAPS_STYLE, width: 30, flexShrink: 0 }}>RAM</span>
          <div style={{ flex: 1, height: 5, borderRadius: 3, background: 'var(--surface-3)', position: 'relative', overflow: 'hidden' }}>
            <div
              style={{
                position: 'absolute', left: 0, top: 0, bottom: 0,
                width: `${Math.min(ramPct, 100)}%`,
                borderRadius: 3,
                background: 'linear-gradient(90deg, var(--ios-blue), var(--ios-blue-light))',
                transition: 'width 1s linear',
              }}
            />
          </div>
          <span style={{ fontFamily: 'var(--font-mono)', fontSize: S(11), color: 'var(--text-secondary)', fontFeatureSettings: '"tnum"', flexShrink: 0 }}>
            {ramUsedGb}<span style={{ color: 'var(--text-disabled)' }}>/{ramTotalGb}G</span>
          </span>
        </div>
      )}

      <div className="flex-1 flex items-end" style={{ margin: '10px -18px 0' }}>
        <div style={{ width: '100%' }}>{chart}</div>
      </div>
    </div>
  )
}

// ── Skin component (iframe sandboxed + postMessage) ────────────────────────

function SystemMonitorSkin({ widget, effectiveCols, layoutColumns = 2, theme }: {
  widget: SystemMonitorData
  effectiveCols?: number
  layoutColumns?: number
  theme?: Record<string, string>
}) {
  const size = (widget.size ?? 'medium') as WidgetSize
  const h = SIZE_HEIGHT[size]
  const colSpan = effectiveCols ?? 2
  const w = calcWidgetWidth(colSpan, layoutColumns)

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
        srcDoc={buildSkinSrcDoc(widget._skin_html!, w, h, theme)}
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
  theme,
}: {
  widget: SystemMonitorData
  effectiveCols?: number
  layoutColumns?: number
  theme?: Record<string, string>
}) {
  if (widget._skin_html) {
    return <SystemMonitorSkin widget={widget} effectiveCols={effectiveCols} layoutColumns={layoutColumns} theme={theme} />
  }
  return <SystemMonitorNative widget={widget} />
}
