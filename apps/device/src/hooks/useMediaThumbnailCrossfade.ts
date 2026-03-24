import { useEffect, useRef, useState } from 'react'

/**
 * Gerencia o crossfade de thumbnails estilo Galaxy:
 * - Precarrega a imagem antes de exibir para evitar flash
 * - Mantém a capa saindo visível durante a animação de fade out
 */
export function useMediaThumbnailCrossfade(thumbnailB64: string | null | undefined) {
  const [displayThumb, setDisplayThumb] = useState<string | null>(thumbnailB64 ?? null)
  const [exitingThumb, setExitingThumb] = useState<string | null>(null)
  const latestThumbRef = useRef(thumbnailB64)

  useEffect(() => {
    const incoming = thumbnailB64 ?? null
    if (incoming === latestThumbRef.current) return
    latestThumbRef.current = incoming

    // Sem capa nova: fade out para estado padrão
    if (!incoming) {
      if (displayThumb) setExitingThumb(displayThumb)
      setDisplayThumb(null)
      return
    }

    // Primeira imagem: exibe direto sem crossfade
    if (!displayThumb) {
      setDisplayThumb(incoming)
      return
    }

    // Preload invisível — aguarda decodificação antes de trocar
    const img = new Image()
    img.src = `data:image/jpeg;base64,${incoming}`
    img.onload = () => {
      setExitingThumb(displayThumb)
      setDisplayThumb(incoming)
    }
  }, [thumbnailB64]) // eslint-disable-line react-hooks/exhaustive-deps

  // Limpa overlay de saída após a animação terminar
  useEffect(() => {
    if (!exitingThumb) return
    const timer = setTimeout(() => setExitingThumb(null), 300)
    return () => clearTimeout(timer)
  }, [exitingThumb])

  return { displayThumb, exitingThumb }
}
