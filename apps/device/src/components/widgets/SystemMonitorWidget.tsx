import { useEffect, useRef, useState } from 'react'
import type { SystemMonitorWidget as SystemMonitorData, WidgetSize } from 'shared-types'
import { SIZE_HEIGHT, calcWidgetWidth, widgetTitle } from 'shared-types'
import { buildSkinSrcDoc } from '../../utils/skinUtils'
import { BarMeter, CalibrationRail, LiveDot, Nameplate, WidgetEmpty } from './InstrumentParts'
import { S, P, getWidgetForm } from './widgetForm'

const HISTORY_LENGTH = 40

/**
 * SystemMonitorWidget — painel de bordo do sistema.
 *
 * Número principal + barras calibradas (RAM/DISK) + histórico em área com
 * gridlines técnicas. display_fields controla quais seções aparecem.
 *
 * Responsivo: 1 linha mostra número + histórico (ou só o número + barra quando o
 * card é estreito); 2 linhas acrescenta NET/DSK e a barra de RAM; 3–4 linhas
 * ganham barras de RAM E DISCO + histórico alto. Sob carga o ACENTO muda
 * (azul → âmbar → vermelho) mas o fundo nunca; status em texto só quando há algo
 * a dizer (normal = apenas o dot respirando).
 *
 * _style: CSS variables sobrepostas. Ex: {"--sysmon-accent": "#a855f7"}
 * _skin_html: skin HTML alternativo (ver SystemMonitorSkin).
 */

function getDisplayFields(widget: SystemMonitorData): Set<string> {
  const fields = widget.display_fields
  if (!fields || fields.length === 0) {
    return new Set(['cpu', 'ram', 'net', 'disk', 'sparkline'])
  }
  return new Set(fields)
}

const CAPS_STYLE: React.CSSProperties = {
  fontFamily: 'var(--font-sans)',
  fontSize: S(10),
  fontWeight: 600,
  letterSpacing: '0.12em',
  textTransform: 'uppercase',
  color: 'var(--text-tertiary)',
}

function SystemMonitorNative({ widget }: { widget: SystemMonitorData }) {
  const form = getWidgetForm(widget)
  const fields = getDisplayFields(widget)
  const showCpu       = fields.has('cpu')
  const showRam       = fields.has('ram')
  const showSparkline = fields.has('sparkline')
  const showNet       = fields.has('net')
  const showDisk      = fields.has('disk')
  const hasAnything   = showCpu || showRam || showSparkline || showNet || showDisk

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
  const diskPct = widget.disk_total_gb && widget.disk_total_gb > 0
    ? ((widget.disk_used_gb ?? 0) / widget.disk_total_gb) * 100
    : 0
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
    'var(--sysmon-accent, var(--accent))'
  const statusText = status === 'critical' ? 'Crítico' : status === 'high' ? 'Carga alta' : null

  // ── Gráfico (área com glow + gridlines técnicas) ──
  // Com 1 amostra o traço vira uma linha tracejada no nível atual — o painel
  // nunca fica vazio esperando o segundo tick.
  const chartW = 200
  const chartH = form.stage ? 150 : form.roomy ? 92 : form.single ? 34 : 58
  let linePath = ''
  let fillPath = ''
  let endY = chartH / 2
  const isFlat = history.length === 1
  if (history.length >= 1) {
    const step = chartW / (HISTORY_LENGTH - 1)
    const y = (v: number) => chartH - (v / 100) * chartH * 0.86 - chartH * 0.07
    if (isFlat) {
      const flatY = y(history[0]).toFixed(1)
      linePath = `M0,${flatY} L${chartW},${flatY}`
    } else {
      linePath = history.map((v, i) => `${i === 0 ? 'M' : 'L'}${(i * step).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
    }
    const lastX = isFlat ? chartW : ((history.length - 1) * step).toFixed(1)
    fillPath = `${linePath} L${lastX},${chartH} L0,${chartH} Z`
    endY = y(history[history.length - 1])
  }
  const gradId = `sysgrad-${widget.id}`
  const hasChart = showSparkline && history.length >= 1
  // Em cards de 1 linha estreitos o gráfico roubaria a leitura — vira barra do
  // protagonista (mesma grandeza, sem eixo de tempo).
  const singleBars = form.single && (form.narrow || !hasChart)

  const chart = hasChart && !singleBars && (
    <svg
      width="100%"
      viewBox={`0 0 ${chartW} ${chartH}`}
      preserveAspectRatio="none"
      // Altura acompanha o perfil (atributo de SVG não aceita calc).
      style={{ display: 'block', height: form.roomy ? '100%' : S(chartH) }}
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
      <path d={fillPath} fill={`url(#${gradId})`} opacity={isFlat ? 0.5 : 1} />
      <path
        d={linePath} fill="none" stroke={accent}
        strokeWidth="1.8" strokeLinejoin="round"
        strokeDasharray={isFlat ? '3 3' : undefined}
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
          key={mainPct.toFixed(1)}
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: P(form.stage ? 64 : form.roomy ? 54 : form.single ? 34 : 50),
            fontWeight: 600,
            color: 'var(--text-primary)',
            fontFeatureSettings: '"tnum"',
            letterSpacing: '-0.03em',
            lineHeight: 0.95,
            // O número é custom (não passa pelo Readout), então o pulso de
            // atualização vem daqui — key por valor reanima o keyframe.
            animation: 'valueTick 420ms var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)) both',
          }}
        >
          {mainPct.toFixed(1)}
        </span>
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: S(form.stage ? 24 : form.roomy ? 22 : form.single ? 14 : 20),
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

  const netDisk = hasDetailed && (showNet || showDisk) && (
    <div style={{ textAlign: 'right', paddingBottom: 4, minWidth: 0 }}>
      {showNet && (
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: S(11), color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"', whiteSpace: 'nowrap' }}>
          NET <span style={{ color: 'var(--text-secondary)' }}>↑{widget.net_sent_mb} ↓{widget.net_recv_mb}</span> MB
        </div>
      )}
      {showDisk && widget.disk_used_gb !== undefined && (
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: S(11), color: 'var(--text-disabled)', fontFeatureSettings: '"tnum"', marginTop: 3, whiteSpace: 'nowrap' }}>
          DSK <span style={{ color: 'var(--text-secondary)' }}>{widget.disk_used_gb}/{widget.disk_total_gb}G</span>
        </div>
      )}
    </div>
  )

  const header = (
    <Nameplate
      label={widgetTitle('system_monitor', widget.label)}
      meta={
        statusText ? (
          <span style={{ color: accent }}>{statusText}</span>
        ) : (
          <LiveDot color={accent} />
        )
      }
      metaColor={accent}
    />
  )

  if (!hasAnything) {
    return (
      <div
        className="widget-card h-full border flex"
        style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.07)', padding: 10 }}
      >
        <WidgetEmpty title="Sem métricas" hint="Escolha os campos deste monitor" compact={form.single} />
      </div>
    )
  }

  // ── 1 linha: leitura + (histórico ou barra do protagonista) ──
  if (form.single) {
    return (
      <div
        className="widget-card h-full border flex flex-col"
        style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.07)', padding: '10px 14px', overflow: 'hidden' }}
      >
        {header}
        <div className="flex-1 flex items-end justify-between" style={{ gap: 14, minWidth: 0 }}>
          {bigNumber}
          {singleBars ? (
            <div style={{ flex: 1, minWidth: 0, paddingBottom: 8 }}>
              <CalibrationRail value={mainPct} accent={accent} height={6} divisions={20} majorEvery={5} />
            </div>
          ) : (
            <div style={{ flex: 1, minWidth: 0, alignSelf: 'flex-end', marginRight: -14 }}>{chart}</div>
          )}
        </div>
      </div>
    )
  }

  // ── 2+ linhas: leitura + NET/DSK + barras + histórico ──
  const barValue = (used: string, total: number) => (
    <>{used}<span style={{ color: 'var(--text-disabled)' }}>/{total}G</span></>
  )

  return (
    <div
      className="widget-card h-full border flex flex-col"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        padding: form.roomy ? '16px 18px 0' : '14px 18px 0',
        overflow: 'hidden',
      }}
    >
      {header}

      <div className="flex items-end justify-between" style={{ marginTop: 8, gap: 12 }}>
        {bigNumber}
        {netDisk}
      </div>

      {(showRam && showCpu) || (showDisk && widget.disk_total_gb) ? (
        <div className="flex flex-col" style={{ gap: form.roomy ? 8 : 7, marginTop: form.roomy ? 14 : 11 }}>
          {showRam && showCpu && (
            <BarMeter
              label="RAM"
              pct={ramPct}
              accent="var(--ios-blue)"
              labelWidth={52}
              value={barValue(ramUsedGb, ramTotalGb)}
            />
          )}
          {form.roomy && showDisk && !!widget.disk_total_gb && (
            <BarMeter
              label="DISCO"
              pct={diskPct}
              accent="var(--stat-cyan)"
              labelWidth={52}
              value={barValue(String(widget.disk_used_gb ?? 0), Math.round(widget.disk_total_gb))}
            />
          )}
        </div>
      ) : null}

      <div className="flex-1 flex items-end" style={{ margin: `${form.roomy ? 12 : 10}px -18px 0`, minHeight: 0 }}>
        <div style={{ width: '100%', height: form.roomy ? '100%' : undefined }}>{hasChart ? chart : null}</div>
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
    <div style={{ width: '100%', height: h, borderRadius: 26, overflow: 'hidden', flexShrink: 0 }}>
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
