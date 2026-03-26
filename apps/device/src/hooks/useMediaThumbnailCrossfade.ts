import { useEffect, useRef, useMemo, useState } from 'react'

/**
 * Gerencia o crossfade de thumbnails estilo Galaxy:
 * - Precarrega a imagem antes de exibir para evitar flash
 * - Mantém a capa saindo visível durante a animação de fade out
 */
export function useMediaThumbnailCrossfade(thumbnailB64: string | null | undefined) {
  const incoming = useMemo(() => thumbnailB64 ?? null, [thumbnailB64])
  const [displayThumb, setDisplayThumb] = useState<string | null>(incoming)
  const [exitingThumb, setExitingThumb] = useState<string | null>(null)
  const latestThumbRef = useRef(incoming)
  const displayThumbRef = useRef(displayThumb)

  useEffect(() => {
    displayThumbRef.current = displayThumb
  }, [displayThumb])

  useEffect(() => {
    if (incoming === latestThumbRef.current) return
    latestThumbRef.current = incoming
    const currentDisplay = displayThumbRef.current

    // Sem capa nova: fade out para estado padrão
    if (!incoming) {
      if (currentDisplay) setExitingThumb(currentDisplay)
      setDisplayThumb(null)
      return
    }

    // Primeira imagem: exibe direto sem crossfade
    if (!currentDisplay) {
      setDisplayThumb(incoming)
      return
    }

    // Preload invisível — aguarda decodificação antes de trocar
    const img = new Image()
    img.src = `data:image/jpeg;base64,${incoming}`
    img.onload = () => {
      setExitingThumb(displayThumbRef.current)
      setDisplayThumb(incoming)
    }
  }, [incoming])

  // Limpa overlay de saída após a animação terminar
  useEffect(() => {
    if (!exitingThumb) return
    const timer = setTimeout(() => setExitingThumb(null), 300)
    return () => clearTimeout(timer)
  }, [exitingThumb])

  return { displayThumb, exitingThumb }
}
