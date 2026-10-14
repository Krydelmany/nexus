import { useEffect, useRef, useState } from 'react'
import type { MediaPlayerWidget as MediaPlayerWidgetData, ActionPayload } from 'shared-types'
import { TouchSlider } from './TouchSlider'
import { ProgressBar, type ProgressBarHandle } from './ProgressBar'
import { useMediaThumbnailCrossfade } from '../../hooks/useMediaThumbnailCrossfade'
import { MEDIA_IDLE_TITLE, SIZE_HEIGHT, calcWidgetWidth, DEFAULT_WIDGET_SIZE } from 'shared-types'
import { buildSkinSrcDoc } from '../../utils/skinUtils'
import { S, P, getWidgetForm } from './widgetForm'

// ---------------------------------------------------------------------------
// MediaSkin — renderiza iframe de tema visual com dados reais de mídia
// ---------------------------------------------------------------------------

function MediaSkin({ widget, effectiveCols, layoutColumns = 2, theme }: {
  widget: MediaPlayerWidgetData
  effectiveCols?: number
  layoutColumns?: number
  theme?: Record<string, string>
}) {
  const size = widget.size ?? DEFAULT_WIDGET_SIZE.media_player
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
    <div style={{ width: '100%', height: h, borderRadius: 26, overflow: 'hidden', flexShrink: 0 }}>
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

  return (
    <MediaPlayerNative
      widget={widget}
      onAction={onAction}
      effectiveCols={effectiveCols}
      layoutColumns={layoutColumns}
      compactForScale={compactForScale}
    />
  )
}

type TransportSize = 'sm' | 'md' | 'lg'

const PLAY_ICON = (
  <svg viewBox="0 0 24 24" fill="currentColor" width="100%" height="100%"><polygon points="8 4 20 12 8 20" /></svg>
)
const PAUSE_ICON = (
  <svg viewBox="0 0 24 24" fill="currentColor" width="100%" height="100%">
    <rect x="6" y="4" width="4" height="16" rx="1.5" /><rect x="14" y="4" width="4" height="16" rx="1.5" />
  </svg>
)

function TransportControls({ widget, onAction, size, accent }: {
  widget: MediaPlayerWidgetData
  onAction: (a: ActionPayload) => void
  size: TransportSize
  accent: string
}) {
  const side = size === 'sm' ? 32 : size === 'md' ? 38 : 46
  const play = size === 'sm' ? 38 : size === 'md' ? 44 : 52
  const icon = size === 'sm' ? 16 : size === 'md' ? 18 : 21

  return (
    <div className="flex items-center" style={{ gap: size === 'sm' ? 8 : size === 'md' ? 12 : 18 }}>
      <button
        type="button"
        onClick={() => onAction(widget.actions?.previous)}
        className="media-skip media-skip-prev touchable flex items-center justify-center"
        aria-label="Faixa anterior"
        style={{ color: 'rgba(255,255,255,0.7)', width: S(side), height: S(side), flexShrink: 0 }}
      >
        <svg width={icon} height={icon} viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z" /></svg>
      </button>
      <button
        type="button"
        onClick={() => onAction(widget.actions?.play_pause)}
        className="media-play touchable rounded-full flex items-center justify-center"
        aria-label={widget.playing ? 'Pausar mídia' : 'Reproduzir mídia'}
        style={{
          position: 'relative',
          width: S(play), height: S(play),
          background: `color-mix(in srgb, ${accent} 18%, rgba(255,255,255,0.1))`,
          border: `1px solid color-mix(in srgb, ${accent} 35%, rgba(255,255,255,0.12))`,
          color: '#fff',
          flexShrink: 0,
        }}
      >
        <span className="media-icon" data-visible={widget.playing ? 'false' : 'true'} style={{ padding: S(icon * 0.28) }}>
          {PLAY_ICON}
        </span>
        <span className="media-icon" data-visible={widget.playing ? 'true' : 'false'} style={{ padding: S(icon * 0.28) }}>
          {PAUSE_ICON}
        </span>
      </button>
      <button
        type="button"
        onClick={() => onAction(widget.actions?.next)}
        className="media-skip media-skip-next touchable flex items-center justify-center"
        aria-label="Próxima faixa"
        style={{ color: 'rgba(255,255,255,0.7)', width: S(side), height: S(side), flexShrink: 0 }}
      >
        <svg width={icon} height={icon} viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z" /></svg>
      </button>
    </div>
  )
}

function Artwork({ thumb, size, radius = 14, fit = 'cover' }: {
  thumb: string | null
  size: number | '100%'
  radius?: number
  fit?: 'cover' | 'contain'
}) {
  return (
    <div
      className="overflow-hidden flex items-center justify-center relative"
      style={{
        width: size === '100%' ? '100%' : S(size),
        height: size === '100%' ? '100%' : S(size),
        borderRadius: radius,
        background: 'linear-gradient(135deg, rgba(60,50,80,0.5) 0%, rgba(30,50,30,0.5) 100%)',
        boxShadow: '0 10px 32px rgba(0,0,0,0.55)',
        border: '1px solid rgba(255,255,255,0.06)',
        flexShrink: 0,
      }}
    >
      {thumb ? (
        <img
          src={`data:image/jpeg;base64,${thumb}`}
          alt=""
          className="w-full h-full"
          width={typeof size === 'number' ? size : 300}
          height={typeof size === 'number' ? size : 300}
          style={{ objectFit: fit }}
        />
      ) : (
        <>
          <div className="absolute inset-0" style={{
            background: 'radial-gradient(circle at 30% 40%, rgba(255,255,255,0.08) 0%, transparent 50%), radial-gradient(circle at 70% 60%, rgba(255,255,255,0.04) 0%, transparent 40%)',
          }} />
          <svg className="relative z-10" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="1.5">
            <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
          </svg>
        </>
      )}
    </div>
  )
}

function MediaPlayerNative({
  widget,
  onAction,
  effectiveCols,
  layoutColumns,
  compactForScale,
}: {
  widget: MediaPlayerWidgetData
  onAction: (a: ActionPayload) => void
  effectiveCols?: number
  layoutColumns?: number
  compactForScale: boolean
}) {
  const form = getWidgetForm(widget, effectiveCols, layoutColumns)
  const [localVolume, setLocalVolume] = useState<number | null>(null)
  const volumeResetRef = useRef<number>(0)

  const hasTrack = Boolean(widget.title) && widget.title !== MEDIA_IDLE_TITLE
  // Sem mídia ativa o backend pode manter o ÚLTIMO thumbnail no layout — o card
  // dizia "Nenhuma mídia" exibindo a capa da faixa anterior (parecia bug). A capa
  // só existe quando existe faixa; o crossfade cuida do fade out da antiga.
  const { displayThumb, exitingThumb } = useMediaThumbnailCrossfade(hasTrack ? widget.thumbnail_b64 : null)
  const displayVolume = localVolume ?? (widget.volume ?? 50)

  // Modos por forma física — o card encolhe com elegância em vez de espremer
  const mode: 'micro' | 'strip' | 'standard' | 'roomy' =
    form.single ? (form.width < 260 ? 'micro' : 'strip') : form.roomy ? 'roomy' : 'standard'
  const accent = 'var(--media-accent, var(--accent))'
  const title = widget.title || 'Nenhuma mídia ativa'
  const subtitle = hasTrack ? [widget.artist, widget.album].filter(Boolean).join(' · ') : 'Toque em reproduzir'

  const commitVolume = (v: number) => {
    onAction({ command: 'media.set_volume', args: { value: v } })
    volumeResetRef.current = window.setTimeout(() => setLocalVolume(null), 1500)
  }

  // ── MICRO (1 linha estreita) — o card vira a capa: transporte + trilho ──
  if (mode === 'micro') {
    return (
      <div
        className="media-player overflow-hidden relative h-full"
        data-layout={compactForScale ? 'scaled-compact' : 'standard'}
        data-media-mode="micro"
      >
        {displayThumb ? (
          <img
            src={`data:image/jpeg;base64,${displayThumb}`}
            alt=""
            className="absolute inset-0 w-full h-full"
            width={300}
            height={300}
            style={{ objectFit: 'cover', opacity: 0.5, transform: 'scale(1.08)' }}
          />
        ) : null}
        <div className="media-scrim" />
        <div className="relative z-10 flex flex-col h-full" style={{ padding: '8px 10px', gap: 4 }}>
          <span
            className="truncate"
            style={{ fontFamily: 'var(--font-sans)', fontSize: S(11), fontWeight: 600, color: '#fff', letterSpacing: '-0.01em' }}
          >
            {title}
          </span>
          <div className="flex-1 flex items-center justify-center">
            <TransportControls widget={widget} onAction={onAction} size="sm" accent={accent} />
          </div>
          <MediaProgressSlider widget={widget} onAction={onAction} compact barHeight="4px" times={false} />
        </div>
      </div>
    )
  }

  // ── STRIP (1 linha larga) — capa pequena + faixa + transporte ──
  if (mode === 'strip') {
    return (
      <div
        className="media-player overflow-hidden relative h-full"
        data-layout={compactForScale ? 'scaled-compact' : 'standard'}
        data-media-mode="strip"
      >
        {displayThumb && <div className="media-ambient" style={{ backgroundImage: `url(data:image/jpeg;base64,${displayThumb})` }} />}
        <div className="media-scrim" />
        <div className="relative z-10 flex items-center h-full" style={{ padding: '10px 14px', gap: 14 }}>
          <Artwork thumb={displayThumb} size={62} radius={12} />
          <div className="flex-1 flex flex-col justify-center" style={{ minWidth: 0, gap: 3 }}>
            <span
              className="truncate"
              style={{ fontFamily: 'var(--font-sans)', fontSize: P(14), fontWeight: 600, color: '#fff', lineHeight: 1.2, letterSpacing: '-0.01em' }}
            >
              {title}
            </span>
            <span
              className="truncate"
              style={{ fontFamily: 'var(--font-sans)', fontSize: S(11), color: 'rgba(255,255,255,0.55)', lineHeight: 1.15 }}
            >
              {subtitle}
            </span>
            <div style={{ margin: '2px -2px 0' }}>
              <MediaProgressSlider widget={widget} onAction={onAction} compact barHeight="4px" />
            </div>
          </div>
          <TransportControls widget={widget} onAction={onAction} size="sm" accent={accent} />
        </div>
      </div>
    )
  }

  // ── STANDARD / ROOMY — capa + informação + progresso + volume ──
  const roomy = mode === 'roomy'
  const artSize = roomy ? (form.stage ? 168 : 132) : compactForScale ? 78 : 90
  const artRadius = roomy ? 18 : 14
  const controlSize: TransportSize = roomy ? 'lg' : compactForScale ? 'sm' : 'md'
  const barHeight = roomy ? '6px' : '5px'
  const volumeIconSize = roomy ? 16 : 13

  return (
    <div
      className="media-player overflow-hidden relative h-full"
      data-layout={compactForScale ? 'scaled-compact' : 'standard'}
      data-media-mode={mode}
    >
      {displayThumb && <div className="media-ambient" style={{ backgroundImage: `url(data:image/jpeg;base64,${displayThumb})` }} />}
      <div className="media-scrim" />

      <div className="relative z-10 flex flex-col h-full">
        <div
          className="flex"
          style={{
            gap: roomy ? 20 : compactForScale ? 12 : 16,
            padding: roomy ? '18px 18px 10px' : compactForScale ? '10px 14px 4px' : '16px 16px 8px',
            flex: roomy ? 1 : undefined,
            minHeight: 0,
          }}
        >
          <div className="relative shrink-0">
            {exitingThumb && (
              <img
                src={`data:image/jpeg;base64,${exitingThumb}`}
                alt=""
                className="absolute inset-0 w-full h-full object-cover"
                width={artSize}
                height={artSize}
                style={{ animation: 'thumbFadeOut 0.25s ease-out forwards', zIndex: 2, borderRadius: artRadius }}
              />
            )}
            <Artwork thumb={displayThumb} size={artSize} radius={artRadius} />
          </div>

          <div className="flex-1 min-w-0 flex flex-col" style={{ justifyContent: roomy ? 'center' : 'space-between', gap: roomy ? 14 : 0 }}>
            <div className="flex flex-col" style={{ gap: roomy ? 6 : 2, minWidth: 0 }}>
              <span
                className="truncate"
                style={{ fontSize: P(roomy ? (form.stage ? 30 : 22) : 15), color: '#fff', lineHeight: 1.2, letterSpacing: '-0.01em', fontFamily: 'var(--font-sans)', fontWeight: 600 }}
              >
                {title}
              </span>
              {hasTrack ? (
                <>
                  {widget.artist && (
                    <span className="truncate" style={{ fontSize: S(roomy ? 14 : 12), lineHeight: 1.15, color: 'rgba(255,255,255,0.58)', fontFamily: 'var(--font-sans)' }}>{widget.artist}</span>
                  )}
                  {widget.album && (
                    <span className="truncate" style={{ fontSize: S(roomy ? 12 : 11), lineHeight: 1.15, color: 'rgba(255,255,255,0.3)', fontFamily: 'var(--font-sans)' }}>{widget.album}</span>
                  )}
                </>
              ) : (
                // Estado ocioso é convite, não vazio: diz o que fazer.
                <span style={{ fontSize: S(roomy ? 13 : 12), lineHeight: 1.15, color: 'rgba(255,255,255,0.45)', fontFamily: 'var(--font-sans)' }}>
                  {subtitle}
                </span>
              )}
            </div>

            <div className="flex items-center" style={{ marginTop: roomy ? 0 : compactForScale ? 2 : 4 }}>
              <TransportControls widget={widget} onAction={onAction} size={controlSize} accent={accent} />
            </div>
          </div>
        </div>

        {/* Progresso só faz sentido com faixa carregada — 0:00/0:00 é chrome morto */}
        {hasTrack && (
          <MediaProgressSlider widget={widget} onAction={onAction} compact={compactForScale && !roomy} barHeight={barHeight} />
        )}

        {/* Volume */}
        <div
          className="flex items-center"
          style={{
            gap: roomy ? 12 : compactForScale ? 8 : 10,
            padding: roomy ? '2px 18px 18px' : compactForScale ? '0 14px 8px' : '0 16px 12px',
          }}
        >
          <svg width={volumeIconSize} height={volumeIconSize} viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="2" className="shrink-0">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
          </svg>
          <TouchSlider
            value={displayVolume}
            trackColor="rgba(255,255,255,0.08)"
            fillColor="rgba(255,255,255,0.5)"
            height={roomy ? '6px' : '5px'}
            knob={false}
            cursor={roomy}
            onChange={(v) => {
              setLocalVolume(v)
              clearTimeout(volumeResetRef.current)
            }}
            onChangeEnd={commitVolume}
          />
          <svg width={volumeIconSize + 1} height={volumeIconSize + 1} viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="2" className="shrink-0">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" /><path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
          </svg>
          <span style={{ minWidth: 28, textAlign: 'right', fontSize: S(10), fontFamily: 'var(--font-mono)', color: 'rgba(255,255,255,0.4)', fontFeatureSettings: '"tnum"' }}>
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
  barHeight,
  times = true,
}: {
  widget: MediaPlayerWidgetData
  onAction: (a: ActionPayload) => void
  compact: boolean
  barHeight: string
  times?: boolean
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
      height={barHeight}
      compact={compact}
      ticks
      times={times}
    />
  )
}
