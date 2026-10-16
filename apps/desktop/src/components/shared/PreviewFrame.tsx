import { forwardRef, useEffect, useImperativeHandle, useReducer, useRef } from 'react'
import type { CSSProperties } from 'react'
import {
  initialPreviewFrameState,
  previewFrameReducer,
  visiblePreviewDoc,
} from './previewFrameState'
import './preview-frame.css'

/** Mesmo valor da transição de opacidade em preview-frame.css. */
const FADE_MS = 220

export interface PreviewFrameHandle {
  /** Envia ao documento que está visível agora (nada acontece se ainda não há um). */
  post: (message: unknown) => void
}

interface PreviewFrameProps {
  srcDoc: string
  title: string
  width: number
  height: number
  /**
   * Um documento terminou de carregar — ainda escondido, se for uma troca. É a hora de
   * mandar o estado do widget por postMessage, para ele já aparecer completo.
   */
  onFrameLoad?: (frameWindow: Window) => void
  className?: string
  style?: CSSProperties
}

/**
 * Prévia de widget/skin em iframe sandboxed que NÃO pisca ao mudar de tamanho ou de HTML:
 * o documento novo carrega por cima, invisível, e entra com fade quando está pronto. Antes
 * do primeiro carregamento mostra um bloco neutro no lugar do vazio.
 */
export const PreviewFrame = forwardRef<PreviewFrameHandle, PreviewFrameProps>(function PreviewFrame(
  { srcDoc, title, width, height, onFrameLoad, className, style },
  ref,
) {
  const [state, dispatch] = useReducer(previewFrameReducer, srcDoc, initialPreviewFrameState)
  const elements = useRef(new Map<number, HTMLIFrameElement>())
  const stateRef = useRef(state)
  const onFrameLoadRef = useRef(onFrameLoad)
  useEffect(() => {
    stateRef.current = state
    onFrameLoadRef.current = onFrameLoad
  })

  useEffect(() => {
    dispatch({ type: 'doc', srcDoc })
  }, [srcDoc])

  const newest = state.docs[state.docs.length - 1]
  const covering = state.docs.length > 1 && newest.loaded
  useEffect(() => {
    if (!covering) return
    const timer = setTimeout(() => dispatch({ type: 'settle' }), FADE_MS + 40)
    return () => clearTimeout(timer)
  }, [covering, newest.key])

  useImperativeHandle(ref, () => ({
    post(message) {
      const visible = visiblePreviewDoc(stateRef.current)
      if (visible) elements.current.get(visible.key)?.contentWindow?.postMessage(message, '*')
    },
  }), [])

  const handleLoad = (key: number) => {
    dispatch({ type: 'loaded', key })
    const frameWindow = elements.current.get(key)?.contentWindow
    if (frameWindow) onFrameLoadRef.current?.(frameWindow)
  }

  const showing = state.docs.some(doc => doc.loaded)

  return (
    <div
      className={className ? `preview-frame ${className}` : 'preview-frame'}
      data-loading={showing ? undefined : 'true'}
      style={{ width, height, ...style }}
    >
      {state.docs.map(doc => (
        <iframe
          key={doc.key}
          ref={element => {
            if (element) elements.current.set(doc.key, element)
            else elements.current.delete(doc.key)
          }}
          className="preview-frame__doc"
          data-loaded={doc.loaded ? 'true' : undefined}
          aria-hidden={doc.loaded ? undefined : true}
          title={title}
          sandbox="allow-scripts"
          tabIndex={-1}
          srcDoc={doc.srcDoc}
          onLoad={() => handleLoad(doc.key)}
        />
      ))}
    </div>
  )
})
