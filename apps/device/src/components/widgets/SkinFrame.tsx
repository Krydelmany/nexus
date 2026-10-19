import { useEffect, useRef, useState } from 'react'
import { buildSkinSrcDoc } from '../../utils/skinUtils'
import { useSkinViewer } from '../../hooks/skinViewer'
import { SKIN_FADE_MS, initialLayers, pruneBehind, pushLayer, showLayer } from '../../utils/skinLayers'
import './skin-frame.css'

interface SkinFrameProps {
  html: string
  width: number
  height: number
  theme?: Record<string, string>
  title: string
  /** Mensagem `nexus_*` com o estado atual do widget (montada na hora do envio). */
  getMessage: () => unknown
  /** Muda quando os dados do widget mudam: reenvia a mensagem às camadas vivas. */
  sendKey: string
}

// Rede de segurança: se a skin nova nunca disparar `load`, não deixa a antiga presa.
const LOAD_TIMEOUT_MS = 2500

/**
 * Iframe de skin com troca suave. Cada versão do HTML é uma camada; a nova carrega
 * escondida, recebe o estado do widget e só então faz fade por cima da antiga.
 */
export function SkinFrame({ html, width, height, theme, title, getMessage, sendKey }: SkinFrameProps) {
  const viewer = useSkinViewer()
  const [layers, setLayers] = useState(() => initialLayers(html))
  const frames = useRef(new Map<number, HTMLIFrameElement>())
  const timers = useRef(new Set<number>())
  const getMessageRef = useRef(getMessage)
  // Sempre a mensagem mais recente (atualizada antes dos efeitos que a enviam).
  useEffect(() => {
    getMessageRef.current = getMessage
  })

  // Skin nova: empilha (derivado das props, no render).
  const stacked = pushLayer(layers, html)
  if (stacked !== layers) setLayers(stacked)

  const post = (frame: HTMLIFrameElement | undefined) => {
    frame?.contentWindow?.postMessage(getMessageRef.current(), '*')
  }

  const reveal = (key: number) => {
    setLayers(current => showLayer(current, key))
    const timer = window.setTimeout(() => {
      timers.current.delete(timer)
      setLayers(current => pruneBehind(current, key))
    }, SKIN_FADE_MS + 80)
    timers.current.add(timer)
  }

  // Dados novos do widget vão para todas as camadas vivas.
  useEffect(() => {
    frames.current.forEach(frame => post(frame))
  }, [sendKey])

  // Se a camada nova não carregar a tempo, aparece mesmo assim.
  const pending = layers.find(layer => !layer.shown)?.key
  useEffect(() => {
    if (pending === undefined) return
    const live = timers.current
    const timer = window.setTimeout(() => {
      live.delete(timer)
      reveal(pending)
    }, LOAD_TIMEOUT_MS)
    live.add(timer)
    return () => {
      window.clearTimeout(timer)
      live.delete(timer)
    }
  }, [pending])

  useEffect(() => {
    const live = timers.current
    return () => live.forEach(timer => window.clearTimeout(timer))
  }, [])

  return (
    <div className="skin-frame" style={{ height, borderRadius: 26 }}>
      {layers.map(layer => (
        <iframe
          key={layer.key}
          ref={element => {
            if (element) frames.current.set(layer.key, element)
            else frames.current.delete(layer.key)
          }}
          className="skin-frame__layer"
          data-shown={layer.shown || undefined}
          srcDoc={buildSkinSrcDoc(layer.html, width, height, theme, viewer)}
          onLoad={event => {
            post(event.currentTarget)
            reveal(layer.key)
          }}
          sandbox="allow-scripts"
          width={width}
          height={height}
          title={title}
        />
      ))}
    </div>
  )
}
