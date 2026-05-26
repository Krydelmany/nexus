/**
 * Preview de skins na galeria do desktop.
 *
 * Reaproveita o contrato de render do device (apps/device/src/utils/skinUtils.ts):
 * iframe sandboxed com srcDoc + postMessage (nexus_media / nexus_sysmon).
 * Aqui geramos dados de EXEMPLO animados para mostrar a skin "em uso", sem
 * depender de um device conectado.
 */

// Tamanho natural do preview (escalado por CSS transform no card).
export const PREVIEW_W = 380

export function previewHeight(widgetType: string): number {
  return widgetType === 'system_monitor' ? 150 : 130
}

const SKIN_CSS_VARS = `
  --bg: #0c0c0e;
  --surface-1: #1a1a1d;
  --surface-2: #232326;
  --surface-3: #2d2d31;
  --border: #2d2d31;
  --text-primary: #ececef;
  --text-secondary: #a0a0a8;
  --text-tertiary: #6b6b73;
  --text-disabled: #4a4a52;
  --accent: #7c6ef0;
  --stat-cyan: #22D3EE;
  --sysmon-accent: var(--stat-cyan);
  --success: #22C55E;
  --error: #EF4444;
  --timer-orange: #F59E0B;
  --font-sans: 'Inter', sans-serif;
  --font-mono: 'JetBrains Mono', monospace;
`

export function buildSkinSrcDoc(html: string, w: number, h: number): string {
  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    :root {
      ${SKIN_CSS_VARS}
      --widget-width: ${w}px;
      --widget-height: ${h}px;
    }
    *, *::before, *::after { box-sizing: border-box; }
    html, body {
      margin: 0; padding: 0;
      width: ${w}px; height: ${h}px;
      overflow: hidden;
      position: relative;
    }
  </style>
</head>
<body>${html}</body>
</html>`
}

const clamp = (n: number, lo = 0, hi = 100) => Math.max(lo, Math.min(hi, n))

// Faixa fictícia "tocando" — barra de progresso anda e dá loop.
function sampleMedia(elapsedMs: number) {
  const duration_s = 213
  const position_s = Math.floor(elapsedMs / 1000) % duration_s
  return {
    type: 'nexus_media',
    data: {
      title: 'Midnight City',
      artist: 'M83',
      album: 'Hurry Up, We’re Dreaming',
      playing: true,
      position_s,
      duration_s,
      volume: 72,
      thumbnail_b64: null,
      ts: Date.now(),
    },
  }
}

// CPU/RAM/rede oscilando suavemente.
function sampleSysmon(elapsedMs: number) {
  const t = elapsedMs / 1000
  const cpu = clamp(38 + Math.sin(t / 2) * 22 + Math.sin(t * 1.7) * 9)
  const ram_pct = clamp(54 + Math.sin(t / 3 + 1) * 12)
  const ram_total_mb = 16384
  return {
    type: 'nexus_sysmon',
    data: {
      cpu_percent: Math.round(cpu * 10) / 10,
      ram_used_mb: Math.round((ram_pct / 100) * ram_total_mb),
      ram_total_mb,
      ram_pct: Math.round(ram_pct * 10) / 10,
      net_sent_mb: Math.round((2 + Math.abs(Math.sin(t)) * 6) * 10) / 10,
      net_recv_mb: Math.round((5 + Math.abs(Math.cos(t / 1.5)) * 14) * 10) / 10,
      disk_used_gb: 312,
      disk_total_gb: 512,
      display_fields: ['cpu', 'ram', 'net', 'disk', 'sparkline'],
      ts: Date.now(),
    },
  }
}

export function sampleMessage(widgetType: string, elapsedMs: number) {
  return widgetType === 'system_monitor' ? sampleSysmon(elapsedMs) : sampleMedia(elapsedMs)
}
