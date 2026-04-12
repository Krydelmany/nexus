import { useEffect, useRef, useState } from 'react'
import type { MediaPlayerWidget as MediaPlayerWidgetData, ActionPayload, WidgetSize } from 'shared-types'
import { TouchSlider } from './TouchSlider'
import { ProgressBar, type ProgressBarHandle } from './ProgressBar'
import { useMediaThumbnailCrossfade } from '../../hooks/useMediaThumbnailCrossfade'

// ---------------------------------------------------------------------------
// MediaSkin — renderiza iframe de tema visual com dados reais de mídia
// ---------------------------------------------------------------------------

const SKIN_TOTAL_WIDTH = 780
const SKIN_GAP = 8
const SKIN_ROW_HEIGHT = 120
const SKIN_ROW_GAP = 8

const SKIN_SIZE_HEIGHT: Record<WidgetSize, number> = {
  small:  120,
  medium: 120,
  tall:   SKIN_ROW_HEIGHT * 2 + SKIN_ROW_GAP,
  large:  SKIN_ROW_HEIGHT * 2 + SKIN_ROW_GAP,
  full:   120,
  screen: SKIN_ROW_HEIGHT * 4 + SKIN_ROW_GAP * 3,
}

const SKIN_CSS_VARS = `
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
  --font-sans: 'Inter', sans-serif;
  --font-mono: 'JetBrains Mono', monospace;
`

function buildSkinSrcDoc(html: string, w: number, h: number): string {
  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    :root {
      ${SKIN_CSS_VARS}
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

function MediaSkin({ widget, effectiveCols, layoutColumns = 2 }: {
  widget: MediaPlayerWidgetData
  effectiveCols?: number
  layoutColumns?: number
}) {
  const size = (widget.size ?? 'medium') as WidgetSize
  const h = SKIN_SIZE_HEIGHT[size] ?? 120
  const colSpan = effectiveCols ?? 2
  const colWidth = (SKIN_TOTAL_WIDTH - (layoutColumns - 1) * SKIN_GAP) / layoutColumns
  const w = Math.round(colSpan * colWidth + (colSpan - 1) * SKIN_GAP)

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
        srcDoc={buildSkinSrcDoc(widget._skin_html!, w, h)}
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

export function MediaPlayerWidget({ widget, onAction, effectiveCols, layoutColumns = 2 }: {
  widget: MediaPlayerWidgetData
  onAction: (a: ActionPayload) => void
  effectiveCols?: number
  layoutColumns?: number
}) {
  if (widget._skin_html) {
    return <MediaSkin widget={widget} effectiveCols={effectiveCols} layoutColumns={layoutColumns} />
  }

  return <MediaPlayerNative widget={widget} onAction={onAction} />
}

function MediaPlayerNative({ widget, onAction }: { widget: MediaPlayerWidgetData, onAction: (a: ActionPayload) => void }) {
  const [localVolume, setLocalVolume] = useState<number | null>(null)
  const volumeResetRef = useRef<number>(0)

  const { displayThumb, exitingThumb } = useMediaThumbnailCrossfade(widget.thumbnail_b64)

  const displayVolume = localVolume ?? (widget.volume ?? 50)

  return (
    <div className="media-player rounded-2xl overflow-hidden relative h-full">
      {displayThumb && (
        <div className="absolute inset-0 pointer-events-none" style={{
          backgroundImage: `url(data:image/jpeg;base64,${displayThumb})`,
          backgroundSize: 'cover',
          backgroundPosition: 'center',
          filter: 'blur(40px) brightness(0.35) saturate(1.6)',
          transform: 'scale(1.3)',
        }} />
      )}

      <div className="absolute inset-0 pointer-events-none" style={{
        background: 'linear-gradient(180deg, rgba(18,18,22,0.55) 0%, rgba(10,10,14,0.8) 100%)',
      }} />

      <div className="relative z-10">
        <div className="flex gap-4 p-4 pb-2">
          <div className="w-[100px] h-[100px] rounded-2xl shrink-0 overflow-hidden flex items-center justify-center relative"
            style={{
              background: 'linear-gradient(135deg, rgba(60,50,80,0.6) 0%, rgba(30,50,30,0.6) 100%)',
              boxShadow: '0 8px 24px rgba(0,0,0,0.5)',
            }}>
            {/* Capa saindo — crossfade overlay */}
            {exitingThumb && (
              <img
                src={`data:image/jpeg;base64,${exitingThumb}`}
                alt=""
                className="absolute inset-0 w-full h-full object-cover"
                style={{ animation: 'thumbFadeOut 0.25s ease-out forwards', zIndex: 2 }}
              />
            )}
            {/* Capa atual (controlada pelo preload) */}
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
                <svg className="relative z-10" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.35)" strokeWidth="1.5">
                  <path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" />
                </svg>
              </>
            )}
          </div>

          <div className="flex-1 min-w-0 flex flex-col justify-between py-1">
            <div className="flex flex-col gap-0.5">
              <span className="text-[15px] font-semibold truncate" style={{ color: '#fff', lineHeight: 1.3, letterSpacing: '-0.01em' }}>
                {widget.title || 'Nenhuma mídia'}
              </span>
              {widget.artist && (
                <span className="text-[12px] truncate" style={{ color: 'rgba(255,255,255,0.55)' }}>{widget.artist}</span>
              )}
              {widget.album && (
                <span className="text-[11px] truncate" style={{ color: 'rgba(255,255,255,0.3)' }}>{widget.album}</span>
              )}
            </div>

            <div className="flex items-center gap-6 mt-2">
              <button
                onClick={() => onAction(widget.actions?.previous)}
                className="media-skip media-skip-prev w-10 h-10 flex items-center justify-center"
                style={{ color: 'rgba(255,255,255,0.7)' }}>
                <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><path d="M6 6h2v12H6zm3.5 6 8.5 6V6z"/></svg>
              </button>
              <button
                onClick={() => onAction(widget.actions?.play_pause)}
                className="media-play w-[46px] h-[46px] rounded-full flex items-center justify-center"
                style={{ background: 'rgba(255,255,255,0.15)', backdropFilter: 'blur(8px)', color: '#fff' }}>
                {widget.playing ? (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1.5" /><rect x="14" y="4" width="4" height="16" rx="1.5" /></svg>
                ) : (
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><polygon points="7 3 21 12 7 21" /></svg>
                )}
              </button>
              <button
                onClick={() => onAction(widget.actions?.next)}
                className="media-skip media-skip-next w-10 h-10 flex items-center justify-center"
                style={{ color: 'rgba(255,255,255,0.7)' }}>
                <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg>
              </button>
            </div>
          </div>
        </div>

        <MediaProgressSlider widget={widget} onAction={onAction} />

        <div className="flex items-center gap-2.5 px-4 pb-4">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="2" className="shrink-0">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
          </svg>
          <TouchSlider
            value={displayVolume}
            trackColor="rgba(255,255,255,0.1)"
            fillColor="rgba(255,255,255,0.4)"
            height="4px"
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
          <span className="text-[10px] min-w-[28px] text-right" style={{ fontFamily: 'var(--font-mono)', color: 'rgba(255,255,255,0.35)', fontFeatureSettings: '"tnum"' }}>
            {displayVolume}%
          </span>
        </div>
      </div>
    </div>
  )
}

function MediaProgressSlider({ widget, onAction }: { widget: MediaPlayerWidgetData, onAction: (a: ActionPayload) => void }) {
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
    />
  )
}

