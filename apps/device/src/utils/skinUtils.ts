/**
 * Utilitários compartilhados para widgets com skin HTML (iframe sandboxed + postMessage).
 *
 * Usado por: MediaPlayerWidget, SystemMonitorWidget, ButtonGridWidget.
 * Dimensões em px vêm da geometria canônica de shared-types (SIZE_HEIGHT/calcWidgetWidth).
 */

export const SKIN_CSS_VARS = `
  --bg: #0c0c0e;
  --surface-1: #1a1a1d;
  --surface-2: #232326;
  --surface-3: #2d2d31;
  --border: #2d2d31;
  --text-primary: #ececef;
  --text-secondary: #a0a0a8;
  --text-tertiary: #6b6b73;
  --text-disabled: #4a4a52;
  --accent: #0A84FF;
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
