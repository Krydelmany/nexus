import { useEffect, useRef, useState } from 'react'
import type { MediaPlayerWidget as MediaPlayerWidgetData, ActionPayload, WidgetSize } from 'shared-types'
import { TouchSlider } from './TouchSlider'
import { ProgressBar, type ProgressBarHandle } from './ProgressBar'
import { useMediaThumbnailCrossfade } from '../../hooks/useMediaThumbnailCrossfade'
import { SIZE_HEIGHT, calcWidgetWidth } from 'shared-types'
import { buildSkinSrcDoc } from '../../utils/skinUtils'

// Escala de fontes/alvos de toque guiada pelo perfil ativo (acessibilidade nativa)
const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`

// ---------------------------------------------------------------------------
// MediaSkin — renderiza iframe de tema visual com dados reais de mídia
// ---------------------------------------------------------------------------

function MediaSkin({ widget, effectiveCols, layoutColumns = 2, theme }: {
  widget: MediaPlayerWidgetData
  effectiveCols?: number
  layoutColumns?: number
  theme?: Record<string, string>
}) {
  const size = (widget.size ?? 'medium') as WidgetSize
  const h = SIZE_HEIGHT[size]
  const colSpan = effectiveCols ?? 2
  const w = calcWidgetWidth(colSpan, layoutColumns)

  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [ready, setReady] = useState(false)

  const sendMediaState = () => {
    iframeRef.current?.contentWindow?.postMessage({
      type: 'nexus_media',
      data: {
        title: widget.title,
        artist: widget.artist,
        album: widget.album,
        playing: widget.playing,
        position_s: widget.position_s,
        duration_s: widget.duration_s,
        volume: widget.volume,
        thumbnail_b64: widget.thumbnail_b64 ?? null,
        ts: Date.now(),
      }
    }, '*')
  }

  useEffect(() => {
    if (ready) sendMediaState()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, widget.title, widget.artist, widget.playing, widget.position_s, widget.volume])

  return (
    <div style={{ width: '100%', height: h, borderRadius: 12, overflow: 'hidden', flexShrink: 0 }}>
      <iframe
        ref={iframeRef}
        srcDoc={buildSkinSrcDoc(widget._skin_html!, w, h, theme)}
        onLoad={() => { setReady(true); sendMediaState() }}
        sandbox="allow-scripts"
        width={w}
        height={h}
        style={{ border: 'none', display: 'block' }}
        title={widget.label ?? 'Media Skin'}
      />
    </div>
  )
}

// ---------------------------------------------------------------------------
// MediaPlayerWidget — widget nativo com dados reais; renderiza skin se _skin_html
// ---------------------------------------------------------------------------

export function MediaPlayerWidget({
  widget,
  onAction,
  effectiveCols,
  layoutColumns = 2,
  compactForScale = false,
  theme,
}: {
  widget: MediaPlayerWidgetData
  onAction: (a: ActionPayload) => void
  effectiveCols?: number
  layoutColumns?: number
  compactForScale?: boolean
  theme?: Record<string, string>
}) {
  if (widget._skin_html) {
    return <MediaSkin widget={widget} effectiveCols={effectiveCols} layoutColumns={layoutColumns} theme={theme} />
  }

  return <MediaPlayerNative widget={widget} onAction={onAction} compactForScale={compactForScale} />
}

function MediaPlayerNative({
  widget,
  onAction,
  compactForScale,
}: {
  widget: MediaPlayerWidgetData
  onAction: (a: ActionPayload) => void
  compactForScale: boolean
}) {
  const [localVolume, setLocalVolume] = useState<number | null>(null)
  const volumeResetRef = useRef<number>(0)

  const { displayThumb, exitingThumb } = useMediaThumbnailCrossfade(widget.thumbnail_b64)

  const displayVolume = localVolume ?? (widget.volume ?? 50)

  return (
    <div
      className="media-player overflow-hidden relative h-full"
      data-layout={compactForScale ? 'scaled-compact' : 'standard'}
    >
      {/* Background blur from album art */}
      {displayThumb && (
        <div className="absolute inset-0 pointer-events-none" style={{
          backgroundImage: `url(data:image/jpeg;base64,${displayThumb})`,
          backgroundSize: 'cover',
          backgroundPosition: 'center',
          filter: 'blur(44px) brightness(0.30) saturate(1.8)',
          transform: 'scale(1.4)',
        }} />
      )}

      {/* Gradient overlay for readability */}
      <div className="absolute inset-0 pointer-events-none" style={{
        background: 'linear-gradient(180deg, rgba(17,17,19,0.45) 0%, rgba(10,10,14,0.82) 100%)',
      }} />

      <div className="relative z-10 flex flex-col h-full">
        {/* Art + Info — orçamento da célula 'large' (210px): arte 90 + coluna de
            info ≤ 99 (3 linhas + controles de 44) p/ sobrar espaço a progresso+volume */}
        <div
          className="flex"
          style={{
            gap: compactForScale ? 12 : 16,
            padding: compactForScale ? '10px 14px 4px' : '16px 16px 8px',
          }}
        >
          {/* Album art — rounded-[14px] with strong shadow */}
          <div className="rounded-[14px] shrink-0 overflow-hidden flex items-center justify-center relative"
            style={{
              width: compactForScale ? 78 : 90,
              height: compactForScale ? 78 : 90,
              background: 'linear-gradient(135deg, rgba(60,50,80,0.5) 0%, rgba(30,50,30,0.5) 100%)',
              boxShadow: '0 10px 32px rgba(0,0,0,0.55)',
              border: '1px solid rgba(255,255,255,0.06)',
            }}>
            {exitingThumb && (
              <img
                src={`data:image/jpeg;base64,${exitingThumb}`}
                alt=""
                className="absolute inset-0 w-full h-full object-cover"
                style={{ animation: 'thumbFadeOut 0.25s ease-out forwards', zIndex: 2 }}
              />
            )}
            {displayThumb ? (
              <img
                src={`data:image/jpeg;base64,${displayThumb}`}
                alt=""
                className="w-full h-full object-cover"
              />
            ) : (
              <>
                <div className="absolute inset-0" style={{
                  background: 'radial-gradient(circle at 30% 40%, rgba(255,255,255,0.08) 0%, transparent 50%), radial-gradient(circle at 70% 60%, rgba(255,255,255,0.04) 0%, transparent 40%)'
                }} />
                <svg className="relative z-10" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="1.5">
                  <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
                </svg>
              </>
            )}
          </div>

          {/* Track info */}
          <div className="flex-1 min-w-0 flex flex-col justify-between py-0.5">
            <div className="flex flex-col gap-0.5">
              <span
                className="font-semibold truncate"
                style={{ fontSize: P(15), color: '#fff', lineHeight: 1.2, letterSpacing: '-0.01em', fontFamily: 'var(--font-sans)' }}
              >
                {widget.title || 'Nenhuma mídia'}
              </span>
              {widget.artist && (
                <span className="truncate" style={{ fontSize: S(12), lineHeight: 1.15, color: 'rgba(255,255,255,0.55)', fontFamily: 'var(--font-sans)' }}>{widget.artist}</span>
              )}
              {widget.album && (
                <span className="truncate" style={{ fontSize: S(11), lineHeight: 1.15, color: 'rgba(255,255,255,0.28)', fontFamily: 'var(--font-sans)' }}>{widget.album}</span>
              )}
            </div>

            {/* Controls — larger touch targets */}
            <div
              className="flex items-center"
              style={{ gap: compactForScale ? 12 : 20, marginTop: compactForScale ? 2 : 4 }}
            >
              <button
                onClick={() => onAction(widget.actions?.previous)}
                className="media-skip media-skip-prev flex items-center justify-center"
                aria-label="Faixa anterior"
                style={{ color: 'rgba(255,255,255,0.65)', width: S(compactForScale ? 34 : 40), height: S(compactForScale ? 34 : 40) }}>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z"/></svg>
              </button>
              <button
                onClick={() => onAction(widget.actions?.play_pause)}
                className="media-play rounded-full flex items-center justify-center"
                aria-label={widget.playing ? 'Pausar mídia' : 'Reproduzir mídia'}
                style={{
                  width: S(compactForScale ? 40 : 44), height: S(compactForScale ? 40 : 44),
                  background: 'rgba(255,255,255,0.15)',
                  backdropFilter: 'blur(12px)',
                  border: '1px solid rgba(255,255,255,0.1)',
                  color: '#fff',
                }}>
                {widget.playing ? (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1.5" /><rect x="14" y="4" width="4" height="16" rx="1.5" /></svg>
                ) : (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><polygon points="8 4 20 12 8 20" /></svg>
                )}
              </button>
              <button
                onClick={() => onAction(widget.actions?.next)}
                className="media-skip media-skip-next flex items-center justify-center"
                aria-label="Próxima faixa"
                style={{ color: 'rgba(255,255,255,0.65)', width: S(compactForScale ? 34 : 40), height: S(compactForScale ? 34 : 40) }}>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg>
              </button>
            </div>
          </div>
        </div>

        <MediaProgressSlider widget={widget} onAction={onAction} compact={compactForScale} />

        {/* Volume bar — slightly thicker */}
        <div
          className="flex items-center"
          style={{
            gap: compactForScale ? 8 : 10,
            padding: compactForScale ? '0 14px 8px' : '0 16px 12px',
          }}
        >
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="2" className="shrink-0">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
          </svg>
          <TouchSlider
            value={displayVolume}
            trackColor="rgba(255,255,255,0.08)"
            fillColor="rgba(255,255,255,0.45)"
            height="5px"
            knob={false}
            onChange={(v) => {
              setLocalVolume(v)
              clearTimeout(volumeResetRef.current)
            }}
            onChangeEnd={(v) => {
              onAction({ command: 'media.set_volume', args: { value: v } })
              volumeResetRef.current = window.setTimeout(() => setLocalVolume(null), 1500)
            }}
          />
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="2" className="shrink-0">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" /><path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
          </svg>
          <span style={{ minWidth: 28, textAlign: 'right', fontSize: S(10), fontFamily: 'var(--font-mono)', color: 'rgba(255,255,255,0.35)', fontFeatureSettings: '"tnum"' }}>
            {displayVolume}%
          </span>
        </div>
      </div>
    </div>
  )
}

function MediaProgressSlider({
  widget,
  onAction,
  compact,
}: {
  widget: MediaPlayerWidgetData
  onAction: (a: ActionPayload) => void
  compact: boolean
}) {
  const progressBarRef = useRef<ProgressBarHandle>(null)

  // Âncora: última posição recebida do servidor + timestamp de quando chegou
  const anchorPosRef = useRef(widget.position_s ?? 0)
  const anchorTimeRef = useRef(0)
  const playingRef = useRef(widget.playing)
  const durationRef = useRef(widget.duration_s ?? 0)

  // Inicializa anchorTimeRef no primeiro render (lado cliente)
  useEffect(() => {
    anchorTimeRef.current = Date.now()
  }, [])

  // Atualiza âncora quando servidor envia nova position_s
  useEffect(() => {
    anchorPosRef.current = widget.position_s ?? 0
    anchorTimeRef.current = Date.now()
  }, [widget.position_s])

  // Sincroniza play/pause — ao pausar congela posição; ao retomar reseta anchorTime
  // para não incluir o tempo de pausa no elapsed (bug: barra adiantada após resume)
  useEffect(() => {
    playingRef.current = widget.playing
    if (!widget.playing) {
      anchorPosRef.current = widget.position_s ?? 0
    } else {
      anchorTimeRef.current = Date.now()
    }
  }, [widget.playing]) // eslint-disable-line react-hooks/exhaustive-deps

  // Sincroniza duração
  useEffect(() => {
    durationRef.current = widget.duration_s ?? 0
  }, [widget.duration_s])

  // Loop rAF — roda uma vez, lê apenas refs, escreve direto no DOM via handle imperativo.
  // Nunca chama setState → zero re-renders por frame.
  useEffect(() => {
    let raf: number
    const tick = () => {
      raf = requestAnimationFrame(tick)
      const duration = durationRef.current
      let pos: number
      if (playingRef.current) {
        const elapsed = (Date.now() - anchorTimeRef.current) / 1000
        pos = anchorPosRef.current + elapsed
        if (duration > 0) pos = Math.min(pos, duration)
      } else {
        pos = anchorPosRef.current
      }
      const pct = duration > 0 ? (pos / duration) * 100 : 0
      progressBarRef.current?.setProgress(pct, pos, duration)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, []) // sem deps — equivalente a componentDidMount

  const handleSeekEnd = (pct: number) => {
    if (widget.duration_s > 0) {
      const pos = Math.round((pct / 100) * widget.duration_s)
      // Atualiza âncora imediatamente para rAF continuar do ponto certo
      anchorPosRef.current = pos
      anchorTimeRef.current = Date.now()
      onAction({ command: 'media.seek', args: { position_s: pos } })
    }
  }

  return (
    <ProgressBar
      ref={progressBarRef}
      onSeek={() => {}}
      onSeekEnd={handleSeekEnd}
      trackColor="rgba(255,255,255,0.12)"
      fillColor="rgba(255,255,255,0.9)"
      height="5px"
      compact={compact}
    />
  )
}
