import { useEffect, useRef } from 'react'
import type { Widget } from 'shared-types'
import { SIZE_HEIGHT, DEFAULT_WIDGET_SIZE, buildSkinSrcDoc, calcWidgetWidth, getEffectiveWidgetCols } from 'shared-types'
import type { WidgetSize } from 'shared-types'
import { messageForWidget } from '../../utils/skinPreview'

/** Chave que muda quando o estado mostrado pela skin muda (faixa, CPU, botões). */
function stateKey(widget: Widget): string {
  return JSON.stringify(messageForWidget(widget, 0).data, (key, value) => (key === 'ts' ? undefined : value))
}

/**
 * Skin desenhada como no device: o mesmo documento de iframe (shared-types), no
 * tamanho real do card (largura das colunas ocupadas × altura do tamanho), com o
 * estado atual do widget enviado por postMessage. Quem miniaturiza é o palco.
 */
export function SkinSurface({ widget, html, columns }: { widget: Widget; html: string; columns: number }) {
  const frameRef = useRef<HTMLIFrameElement>(null)
  const size = (widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small') as WidgetSize
  const width = calcWidgetWidth(getEffectiveWidgetCols(widget, columns), columns)
  const height = SIZE_HEIGHT[size]
  const widgetRef = useRef(widget)
  useEffect(() => {
    widgetRef.current = widget
  })

  const post = () => frameRef.current?.contentWindow?.postMessage(messageForWidget(widgetRef.current, 0), '*')
  const key = stateKey(widget)
  // Dados novos do widget chegam à skin sem recarregar o iframe.
  useEffect(post, [key])

  return (
    <div className="skin-surface" data-skin="true" style={{ height: '100%', borderRadius: 26, overflow: 'hidden', position: 'relative' }}>
      <iframe
        ref={frameRef}
        title={`Skin de ${widget.label ?? widget.type}`}
        sandbox="allow-scripts"
        tabIndex={-1}
        width={width}
        height={height}
        srcDoc={buildSkinSrcDoc(html, width, height)}
        onLoad={post}
        style={{ display: 'block', border: 0, width, height, pointerEvents: 'none', background: 'transparent' }}
      />
    </div>
  )
}
