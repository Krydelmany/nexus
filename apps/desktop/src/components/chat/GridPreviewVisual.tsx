import { useId } from 'react'
import type { Theme } from '../../themes'
import type { ChatMessage } from '../../types/desktop'
import { widgetRect, type CellRect } from '../../utils/gridPreview'

type Props = { gridPreview: NonNullable<ChatMessage['gridPreview']>; T: Theme }

const CELL_SIZE = 14
const GAP = 3
// Margem no viewBox para o blur do glow (feGaussianBlur) não cortar nas bordas do SVG.
const PAD = 6

export function GridPreviewVisual({ gridPreview, T }: Props) {
  const glowId = useId()
  const cols = gridPreview.columns || 2
  const widgetRects = gridPreview.widgets.map(widgetRect)
  const rows = Math.max(
    1,
    widgetRects.reduce((max, r) => Math.max(max, r.y + r.h), 0),
    gridPreview.highlightRed?.reduce((max, h) => Math.max(max, h.y + h.h), 0) || 0,
    gridPreview.highlightGreen?.reduce((max, h) => Math.max(max, h.y + h.h), 0) || 0,
  )

  const width = cols * CELL_SIZE + (cols - 1) * GAP + PAD * 2
  const height = rows * CELL_SIZE + (rows - 1) * GAP + PAD * 2

  const rectPx = (r: CellRect) => ({
    x: PAD + r.x * (CELL_SIZE + GAP),
    y: PAD + r.y * (CELL_SIZE + GAP),
    width: r.w * CELL_SIZE + (r.w - 1) * GAP,
    height: r.h * CELL_SIZE + (r.h - 1) * GAP,
  })

  // Badge de dimensão só faz sentido quando há exatamente um widget em destaque —
  // em criação múltipla (painel de mídia) ou swap (2 widgets) um único "WxH" seria ambíguo.
  const singleGreen = gridPreview.highlightGreen?.length === 1 ? gridPreview.highlightGreen[0] : null

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 8,
        background: T.s1,
        border: `1px solid ${T.border}`,
        borderRadius: 8,
        padding: '6px 8px',
      }}
    >
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ flexShrink: 0 }}>
        <defs>
          <filter id={glowId} x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="1.6" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Grade vazia — representa o grid completo (cols × rows) do layout atual */}
        {Array.from({ length: cols * rows }).map((_, i) => {
          const x = i % cols
          const y = Math.floor(i / cols)
          return <rect key={`bg-${i}`} {...rectPx({ x, y, w: 1, h: 1 })} rx={3} fill={T.s2} stroke={T.border} strokeWidth={1} />
        })}

        {/* Widgets já ocupando o grid — span real (w×h em células), elevação sólida */}
        {gridPreview.widgets.map((w, i) => (
          <g key={`w-${w.id ?? i}`}>
            <title>{w.label || w.type}</title>
            <rect {...rectPx(widgetRects[i])} rx={3} fill={T.s4} stroke={T.border} strokeWidth={1} />
          </g>
        ))}

        {/* Removido — tracejado, sem glow: "saindo" é um sinal mais quieto que "chegando" */}
        {gridPreview.highlightRed?.map((h, i) => (
          <g key={`r-${i}`}>
            <title>Removido</title>
            <rect {...rectPx(h)} rx={3} fill={T.rose} fillOpacity={0.5} stroke={T.rose} strokeWidth={1.5} strokeDasharray="3 2" />
          </g>
        ))}

        {/* Novo/alterado — o único momento de destaque do preview: brilho + pop-in */}
        {gridPreview.highlightGreen?.map((h, i) => (
          <rect
            key={`g-${i}`}
            {...rectPx(h)}
            rx={3}
            fill={T.violet2}
            fillOpacity={0.5}
            stroke={T.violet2}
            strokeWidth={1.5}
            filter={`url(#${glowId})`}
            className="grid-preview-highlight"
          >
            <title>{`${h.w}×${h.h}`}</title>
          </rect>
        ))}
      </svg>

      {singleGreen && (
        <span
          style={{
            fontFamily: T.sans,
            fontSize: 'calc(10px * var(--ui-scale, 1))',
            padding: '2px 7px',
            borderRadius: 5,
            flexShrink: 0,
            background: `${T.violet2}18`,
            color: T.violet2,
            border: `1px solid ${T.violet2}30`,
          }}
        >
          {singleGreen.w}×{singleGreen.h}
        </span>
      )}
    </div>
  )
}
