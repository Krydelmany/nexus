import { useEffect, useRef, useState } from 'react'
import { DEFAULT_WIDGET_SIZE, SIZE_HEIGHT, calcWidgetWidth, getEffectiveWidgetCols } from 'shared-types'
import type { Widget, WidgetSize } from 'shared-types'
import { buildSkinSrcDoc, messageForWidget } from '../../utils/skinPreview'
import { PreviewFrame } from '../shared/PreviewFrame'
import type { PreviewFrameHandle } from '../shared/PreviewFrame'
import { WidgetMiniature } from '../widgets/DeviceMiniature'
import { requestSkinDetail, requestSkinLibrary } from './widgetStudioApi'
import type { SkinMeta } from './widgetStudioState'

interface SkinPickerProps {
  widget: Widget
  columns: number
  /** Id da skin da biblioteca que está ativa agora (null = nenhuma ou não salva). */
  activeSkinId: string | null
  disabled: boolean
  onApply: (skinId: string) => void
  onRestore: () => void
  /** Mostra no palco como o widget fica com a opção sob o ponteiro/foco (null = parar). */
  onPreview?: (preview: SkinPreview | null) => void
}

/** Prévia de aparência no palco: `html: null` é a aparência nativa. */
export type SkinPreview = { html: string | null; name: string }

type LoadedSkin = { meta: SkinMeta; html: string }
type PickerState =
  | { phase: 'loading' }
  | { phase: 'error' }
  | { phase: 'ready'; skins: LoadedSkin[] }

// O HTML de uma skin só muda quando ela é regravada; guardar evita refazer N
// requisições toda vez que o inspetor troca de widget.
const htmlCache = new Map<string, { sig: string; html: string }>()

function widgetFrame(widget: Widget, columns: number) {
  const size = (widget.size ?? DEFAULT_WIDGET_SIZE[widget.type]) as WidgetSize
  const w = calcWidgetWidth(getEffectiveWidgetCols(widget, columns), columns)
  return { size, w, h: SIZE_HEIGHT[size] }
}

function SkinThumb({ html, widget, w, h }: { html: string; widget: Widget; w: number; h: number }) {
  const wrapRef = useRef<HTMLSpanElement>(null)
  const frameRef = useRef<PreviewFrameHandle>(null)
  const [scale, setScale] = useState(0)

  useEffect(() => {
    const element = wrapRef.current
    if (!element) return
    const observer = new ResizeObserver(entries => setScale(entries[0].contentRect.width / w))
    observer.observe(element)
    return () => observer.disconnect()
  }, [w])

  const message = messageForWidget(widget, 0)
  // O preview acompanha o estado do widget (faixa, CPU, botões) sem recarregar o iframe.
  useEffect(() => {
    frameRef.current?.post(message)
  })

  return (
    <span ref={wrapRef} className="skin-picker__thumb" style={{ aspectRatio: `${w} / ${h}` }} aria-hidden="true">
      <PreviewFrame
        ref={frameRef}
        title="Prévia da skin"
        width={w}
        height={h}
        srcDoc={buildSkinSrcDoc(html, w, h)}
        onFrameLoad={frameWindow => frameWindow.postMessage(message, '*')}
        style={{ transform: `scale(${scale})`, visibility: scale > 0 ? 'visible' : 'hidden' }}
      />
    </span>
  )
}

/**
 * Aparência do widget, no próprio inspetor: "Nativa" + as skins salvas que servem
 * para este tipo, cada uma desenhada com o estado atual do widget. Um toque aplica,
 * e o resultado aparece no palco ao lado.
 */
export function SkinPicker({ widget, columns, activeSkinId, disabled, onApply, onRestore, onPreview }: SkinPickerProps) {
  const [state, setState] = useState<PickerState>({ phase: 'loading' })
  const hasSkin = Boolean((widget as { _skin_html?: string })._skin_html)
  const { size, w, h } = widgetFrame(widget, columns)

  useEffect(() => {
    let cancelled = false
    requestSkinLibrary()
      .then(async library => {
        const metas = library.skins.filter(skin => skin.widget_type === widget.type)
        const skins = await Promise.all(metas.map(async meta => {
          const sig = `${meta.html_length}-${meta.created_at}-${meta.updated_at ?? ''}`
          const cached = htmlCache.get(meta.id)
          if (cached && cached.sig === sig) return { meta, html: cached.html }
          const detail = await requestSkinDetail(meta.id)
          htmlCache.set(meta.id, { sig, html: detail.skin.html })
          return { meta, html: detail.skin.html }
        }))
        if (!cancelled) setState({ phase: 'ready', skins })
      })
      .catch(() => { if (!cancelled) setState({ phase: 'error' }) })
    return () => { cancelled = true }
  }, [widget.type])

  const nativeWidget = { ...widget, _skin_html: undefined } as Widget
  // Passar o mouse (ou o foco do teclado) numa opção mostra o resultado no palco;
  // nada é aplicado até o toque. A opção já ativa não precisa de prévia.
  const previewHandlers = (preview: SkinPreview, active: boolean) => ({
    onMouseEnter: () => onPreview?.(active ? null : preview),
    onFocus: () => onPreview?.(active ? null : preview),
    onBlur: () => onPreview?.(null),
  })

  return (
    <div className="skin-picker" aria-busy={state.phase === 'loading'}>
      <div className="skin-picker__grid" role="radiogroup" aria-label="Aparência do widget" onMouseLeave={() => onPreview?.(null)}>
        <button
          type="button"
          role="radio"
          aria-checked={!hasSkin}
          className="skin-picker__tile"
          disabled={disabled}
          {...previewHandlers({ html: null, name: 'Nativa' }, !hasSkin)}
          onClick={() => { onPreview?.(null); if (hasSkin) onRestore() }}
        >
          <span className="skin-picker__thumb skin-picker__thumb--native" style={{ aspectRatio: `${w} / ${h}` }} aria-hidden="true">
            <WidgetMiniature widget={nativeWidget} size={size} columns={columns} />
          </span>
          <span className="skin-picker__name">Nativa</span>
        </button>

        {state.phase === 'loading' && [0, 1].map(index => (
          <span key={index} className="skin-picker__tile skin-picker__tile--loading" aria-hidden="true">
            <span className="skin-picker__thumb" style={{ aspectRatio: `${w} / ${h}` }} />
            <span className="skin-picker__name">&nbsp;</span>
          </span>
        ))}

        {state.phase === 'ready' && state.skins.map(({ meta, html }) => (
          <button
            key={meta.id}
            type="button"
            role="radio"
            aria-checked={activeSkinId === meta.id}
            className="skin-picker__tile"
            title={meta.description ?? meta.name}
            disabled={disabled}
            {...previewHandlers({ html, name: meta.name }, activeSkinId === meta.id)}
            onClick={() => { onPreview?.(null); if (activeSkinId !== meta.id) onApply(meta.id) }}
          >
            <SkinThumb html={html} widget={widget} w={w} h={h} />
            <span className="skin-picker__name">{meta.name}</span>
          </button>
        ))}
      </div>

      {state.phase === 'ready' && state.skins.length === 0 && (
        <p className="skin-picker__note">Nenhuma skin salva para este tipo de widget ainda.</p>
      )}
      {state.phase === 'error' && (
        <p className="skin-picker__note" role="alert">Não foi possível carregar as skins. Confira a conexão com o Nexus Core.</p>
      )}
    </div>
  )
}
