/**
 * Utilitários compartilhados para widgets com skin HTML (iframe sandboxed + postMessage).
 *
 * Usado por: MediaPlayerWidget, SystemMonitorWidget.
 */

import type { WidgetSize } from 'shared-types'

export const SKIN_TOTAL_WIDTH = 780
export const SKIN_GAP = 8
export const SKIN_ROW_HEIGHT = 120
export const SKIN_ROW_GAP = 8

export const SKIN_SIZE_HEIGHT: Record<WidgetSize, number> = {
  small:  120,
  medium: 120,
  tall:   SKIN_ROW_HEIGHT * 2 + SKIN_ROW_GAP,
  large:  SKIN_ROW_HEIGHT * 2 + SKIN_ROW_GAP,
  full:   120,
  screen: SKIN_ROW_HEIGHT * 4 + SKIN_ROW_GAP * 3,
}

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
