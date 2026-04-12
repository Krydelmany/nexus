import { useRef, useState, useEffect } from 'react'
import type { HtmlWidget as HtmlWidgetData, WidgetSize } from 'shared-types'

// ---------------------------------------------------------------------------
// Dimensões em pixels no Raspberry Pi 7" 800×480
// Grid: p-2.5 (10px padding cada lado) → 780px de largura disponível
// gap-2 (8px) entre colunas e linhas
// ---------------------------------------------------------------------------
const TOTAL_WIDTH = 780
const GAP = 8
const ROW_HEIGHT = 120
const ROW_GAP = 8

const SIZE_HEIGHT: Record<WidgetSize, number> = {
  small:  120,
  medium: 120,
  tall:   ROW_HEIGHT * 2 + ROW_GAP,       // 248
  large:  ROW_HEIGHT * 2 + ROW_GAP,       // 248
  full:   120,
  screen: ROW_HEIGHT * 4 + ROW_GAP * 3,  // 504 — tela cheia
}

const SIZE_COL_SPAN: Record<WidgetSize, number> = {
  small:  1,
  medium: 2,
  tall:   1,
  large:  2,
  full:   4,
  screen: 4,
}

/**
 * Calcula a largura real em px do widget dado o span de colunas e o número de colunas do grid.
 * Leva em conta o gap entre colunas.
 */
function calcWidth(colSpan: number, layoutColumns: number): number {
  const colWidth = (TOTAL_WIDTH - (layoutColumns - 1) * GAP) / layoutColumns
  return Math.round(colSpan * colWidth + (colSpan - 1) * GAP)
}

// CSS variables do design system injetadas no :root do iframe
const CSS_VARS = `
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
  --success: #22C55E;
  --error: #EF4444;
  --timer-orange: #F59E0B;
  --stat-cyan: #22D3EE;
  --spotify-green: #1DB954;
  --font-sans: 'Inter', sans-serif;
  --font-mono: 'JetBrains Mono', monospace;
`

function buildSrcDoc(html: string, w: number, h: number): string {
  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    :root {
      ${CSS_VARS}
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

export function HtmlWidget({
  widget,
  effectiveCols,
  layoutColumns = 2,
  onConfigEdit,
}: {
  widget: HtmlWidgetData
  effectiveCols?: number
  layoutColumns?: number
  onConfigEdit?: (w: HtmlWidgetData) => void
}) {
  const size = (widget.size ?? 'medium') as WidgetSize
  const h = SIZE_HEIGHT[size] ?? 120
  const colSpan = effectiveCols ?? SIZE_COL_SPAN[size] ?? 1
  const w = calcWidth(colSpan, layoutColumns)

  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [iframeReady, setIframeReady] = useState(false)

  const sendConfig = () => {
    if (widget._config) {
      iframeRef.current?.contentWindow?.postMessage(
        { type: 'nexus_config', config: widget._config }, '*'
      )
    }
  }

  const handleLoad = () => {
    setIframeReady(true)
    sendConfig()
  }

  useEffect(() => {
    if (iframeReady) sendConfig()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [iframeReady, widget._config])

  const hasConfig = !!widget._config_schema?.length

  return (
    // Wrapper externo relativo — sem overflow:hidden para não clipar o botão ⚙️
    <div style={{ position: 'relative', width: '100%', height: h, flexShrink: 0 }}>
      {hasConfig && onConfigEdit && (
        <button
          onPointerUp={() => onConfigEdit(widget)}
          style={{
            position: 'absolute', top: 6, right: 6, zIndex: 10,
            width: 32, height: 32,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            borderRadius: 8, background: 'rgba(0,0,0,0.55)',
            backdropFilter: 'blur(4px)',
            border: '1px solid rgba(255,255,255,0.12)',
            color: 'var(--text-secondary)', cursor: 'pointer',
          }}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="3"/>
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
          </svg>
        </button>
      )}
      {/* Inner div com overflow:hidden — o iframe não pode vazar */}
      <div style={{ width: '100%', height: h, borderRadius: 12, overflow: 'hidden', background: 'var(--surface-1)' }}>
        <iframe
          ref={iframeRef}
          srcDoc={buildSrcDoc(widget.html, w, h)}
          onLoad={handleLoad}
          sandbox="allow-scripts"
          width={w}
          height={h}
          style={{ border: 'none', display: 'block' }}
          title={widget.label ?? 'HTML Widget'}
        />
      </div>
    </div>
  )
}
