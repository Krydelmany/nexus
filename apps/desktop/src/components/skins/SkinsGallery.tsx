import { useEffect, useState, useRef, useCallback } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import type { Theme } from '../../themes'
import type { Widget } from 'shared-types'
import { SERVER_URL } from '../../config'
import { buildSkinSrcDoc, previewHeight, sampleMessage, PREVIEW_W } from '../../utils/skinPreview'

interface SkinMeta {
  id: string
  name: string
  widget_type: string
  created_at: string
  html_length: number
  description?: string  // prompt usado na criação (captura automática server-side)
}

type FilterKey = 'all' | 'media_player' | 'system_monitor' | 'button_grid'

const TYPE_LABEL: Record<string, string> = {
  media_player: 'Mídia',
  system_monitor: 'Monitor',
  button_grid: 'Deck',
}

const TYPE_ACCENT: Record<string, keyof Theme> = {
  media_player: 'green',
  system_monitor: 'cyan',
  button_grid: 'amber',
}

// ── Preview ao vivo: iframe escalado + dados de exemplo animados ─────────────
function SkinPreview({ html, widgetType }: { html: string; widgetType: string }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [scale, setScale] = useState(1)
  const [ready, setReady] = useState(false)
  const H = previewHeight(widgetType)

  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const ro = new ResizeObserver(() => setScale(el.clientWidth / PREVIEW_W))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  useEffect(() => {
    if (!ready) return
    const start = performance.now()
    const send = () => iframeRef.current?.contentWindow?.postMessage(sampleMessage(widgetType, performance.now() - start), '*')
    send()
    const id = setInterval(send, 500)
    return () => clearInterval(id)
  }, [ready, widgetType])

  return (
    <div ref={containerRef} style={{ width: '100%', height: H * scale, overflow: 'hidden', borderRadius: 10, background: '#0c0c0e' }}>
      <iframe
        ref={iframeRef}
        srcDoc={buildSkinSrcDoc(html, PREVIEW_W, H)}
        onLoad={() => setReady(true)}
        sandbox="allow-scripts"
        width={PREVIEW_W}
        height={H}
        title="skin preview"
        style={{ border: 'none', display: 'block', transform: `scale(${scale})`, transformOrigin: 'top left', pointerEvents: 'none' }}
      />
    </div>
  )
}

// Preview em tamanho real (sem scale) — usado no modal de detalhe.
function SkinPreviewLarge({ html, widgetType }: { html: string; widgetType: string }) {
  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [ready, setReady] = useState(false)
  const W = 760
  const H = widgetType === 'system_monitor' ? 380 : widgetType === 'button_grid' ? 320 : 280

  useEffect(() => {
    if (!ready) return
    const start = performance.now()
    const send = () => iframeRef.current?.contentWindow?.postMessage(sampleMessage(widgetType, performance.now() - start), '*')
    send()
    const id = setInterval(send, 500)
    return () => clearInterval(id)
  }, [ready, widgetType])

  return (
    <div style={{ width: W, height: H, maxWidth: '100%', borderRadius: 12, overflow: 'hidden', background: '#0c0c0e', boxShadow: '0 8px 32px rgba(0,0,0,0.5)' }}>
      <iframe
        ref={iframeRef}
        srcDoc={buildSkinSrcDoc(html, W, H)}
        onLoad={() => setReady(true)}
        sandbox="allow-scripts"
        width={W}
        height={H}
        title="skin preview large"
        style={{ border: 'none', display: 'block', width: '100%', height: '100%' }}
      />
    </div>
  )
}

function SkinDetailModal({ skin, html, T, onClose }: {
  skin: SkinMeta; html: string | undefined; T: Theme; onClose: () => void
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const accent = T[TYPE_ACCENT[skin.widget_type] ?? 'violet'] as string

  return (
    <div
      onClick={onClose}
      style={{
        position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.65)',
        backdropFilter: 'blur(6px)', WebkitBackdropFilter: 'blur(6px)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        zIndex: 100, padding: 24,
        animation: 'msgIn 220ms cubic-bezier(0.16,1,0.3,1) both',
      }}
    >
      <div
        onClick={e => e.stopPropagation()}
        className="nexus-scroll"
        style={{
          background: T.s1, border: `1px solid ${T.border}`, borderRadius: 16,
          maxWidth: 840, width: '100%', maxHeight: '90vh', overflowY: 'auto',
          padding: 22, display: 'flex', flexDirection: 'column', gap: 16,
          boxShadow: '0 12px 64px rgba(0,0,0,0.6)',
        }}
      >
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
              <span style={{ width: 7, height: 7, borderRadius: '50%', background: accent, boxShadow: `0 0 7px ${accent}`, flexShrink: 0 }} />
              <h2 style={{ margin: 0, fontSize: 'calc(16px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{skin.name}</h2>
              <span style={{ fontSize: 'calc(9px * var(--ui-scale, 1))', fontFamily: T.sans, padding: '2px 7px', borderRadius: 5, background: `${accent}18`, color: accent, border: `1px solid ${accent}30`, flexShrink: 0 }}>
                {TYPE_LABEL[skin.widget_type] ?? skin.widget_type}
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3, fontFamily: T.sans }}>
              <span>{fmtDate(skin.created_at)}</span>
              <span style={{ color: T.t4 }}>·</span>
              <span>{(skin.html_length / 1024).toFixed(1)} KB</span>
            </div>
          </div>
          <button
            onClick={onClose}
            title="Fechar (ESC)"
            style={{ width: 30, height: 30, borderRadius: 8, background: T.s2, border: `1px solid ${T.border}`, color: T.t3, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, fontSize: 'calc(14px * var(--ui-scale, 1))' }}
          >
            ✕
          </button>
        </div>

        {/* Preview em tamanho real */}
        <div style={{ display: 'flex', justifyContent: 'center' }}>
          {html
            ? <SkinPreviewLarge html={html} widgetType={skin.widget_type} />
            : <div style={{ padding: 40, color: T.t4, fontSize: 'calc(12px * var(--ui-scale, 1))' }}>carregando preview…</div>}
        </div>

        {/* Prompt da criação */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3, letterSpacing: '0.08em', textTransform: 'uppercase' }}>Prompt da criação</span>
          {skin.description
            ? <p style={{
                margin: 0, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t2, lineHeight: 1.6, whiteSpace: 'pre-wrap',
                background: T.s2, border: `1px solid ${T.border}`, borderLeft: `3px solid ${accent}`,
                borderRadius: 10, padding: '12px 14px', fontFamily: T.sans,
              }}>
                "{skin.description}"
              </p>
            : <p style={{ margin: 0, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t4, fontStyle: 'italic' }}>
                Sem prompt registrado para esta skin (skins salvas antes desta versão não capturaram a origem).
              </p>}
        </div>
      </div>
    </div>
  )
}

function fmtDate(iso: string): string {
  try { return new Date(iso).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', year: 'numeric' }) }
  catch { return iso }
}

function SkinCard({ skin, html, target, onApply, onDelete, onSelect, T, delay }: {
  skin: SkinMeta; html: string | undefined; target: Widget | undefined
  onApply: (s: SkinMeta) => void; onDelete: (s: SkinMeta) => void; onSelect: (s: SkinMeta) => void
  T: Theme; delay: number
}) {
  const [confirmDel, setConfirmDel] = useState(false)
  const [applied, setApplied] = useState(false)
  const accent = T[TYPE_ACCENT[skin.widget_type] ?? 'violet'] as string

  const handleApply = () => {
    if (!target) return
    onApply(skin)
    setApplied(true)
    setTimeout(() => setApplied(false), 1600)
  }

  return (
    <div
      className="widget-card"
      onClick={() => onSelect(skin)}
      title="Ver em tamanho real"
      style={{
        background: T.s1, border: `1px solid ${T.border}`, borderRadius: 12,
        padding: 12, display: 'flex', flexDirection: 'column', gap: 10,
        animation: 'msgIn 460ms cubic-bezier(0.16,1,0.3,1) both', animationDelay: `${delay}ms`,
        cursor: 'pointer',
      }}>
      {html
        ? <SkinPreview html={html} widgetType={skin.widget_type} />
        : <div style={{ height: previewHeight(skin.widget_type), borderRadius: 10, background: T.s3, display: 'flex', alignItems: 'center', justifyContent: 'center', color: T.t4, fontSize: 'calc(11px * var(--ui-scale, 1))' }}>carregando preview…</div>}

      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{skin.name}</span>
        <span style={{
          fontSize: 'calc(9px * var(--ui-scale, 1))', fontFamily: T.sans, padding: '2px 7px', borderRadius: 5, flexShrink: 0,
          background: `${accent}18`, color: accent, border: `1px solid ${accent}30`,
        }}>
          {TYPE_LABEL[skin.widget_type] ?? skin.widget_type}
        </span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3, fontFamily: T.sans }}>
        <span>{fmtDate(skin.created_at)}</span>
        <span style={{ color: T.t4 }}>·</span>
        <span>{(skin.html_length / 1024).toFixed(1)} KB</span>
      </div>

      <div style={{ display: 'flex', gap: 8, marginTop: 2 }} onClick={e => e.stopPropagation()}>
        <button
          onClick={handleApply}
          disabled={!target || applied}
          title={target ? `Aplicar em "${target.label ?? target.id}"` : `Nenhum widget de ${TYPE_LABEL[skin.widget_type] ?? skin.widget_type} no layout`}
          style={{
            flex: 1, padding: '7px 10px', borderRadius: 8, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 600,
            background: applied ? T.greenG : target ? T.violetG : T.s2,
            border: `1px solid ${applied ? T.green : target ? T.borderV : T.border}`,
            color: applied ? T.green : target ? T.violet2 : T.t4,
            cursor: target && !applied ? 'pointer' : 'not-allowed',
            transition: 'all 0.2s cubic-bezier(0.16,1,0.3,1)',
          }}
        >
          {applied ? '✓ Aplicada' : 'Aplicar'}
        </button>
        <button
          onClick={() => { if (confirmDel) { onDelete(skin); setConfirmDel(false) } else { setConfirmDel(true); setTimeout(() => setConfirmDel(false), 2500) } }}
          title="Excluir skin"
          style={{
            padding: '7px 10px', borderRadius: 8, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 600,
            background: confirmDel ? `${T.rose}18` : T.s2,
            border: `1px solid ${confirmDel ? T.rose : T.border}`,
            color: confirmDel ? T.rose : T.t3,
            cursor: 'pointer', transition: 'all 0.2s cubic-bezier(0.16,1,0.3,1)', whiteSpace: 'nowrap',
          }}
        >
          {confirmDel ? 'Confirmar?' : 'Excluir'}
        </button>
      </div>
    </div>
  )
}

export function SkinsGallery({ deviceWidgets }: { deviceWidgets: Widget[] }) {
  const { T } = useTheme()
  const [skins, setSkins] = useState<SkinMeta[]>([])
  const [htmls, setHtmls] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState<FilterKey>('all')
  const [detail, setDetail] = useState<SkinMeta | null>(null)

  const fetchSkins = useCallback(async () => {
    try {
      const res = await fetch(`${SERVER_URL}/api/skins`)
      if (!res.ok) return
      const list: SkinMeta[] = (await res.json()).skins ?? []
      setSkins(list)
      // Busca o HTML de cada skin em paralelo para a preview
      const entries = await Promise.all(list.map(async s => {
        try {
          const d = await fetch(`${SERVER_URL}/api/skins/${s.id}`)
          const json = await d.json()
          return [s.id, json.skin?.html ?? ''] as const
        } catch { return [s.id, ''] as const }
      }))
      setHtmls(Object.fromEntries(entries))
    } catch {
      // backend offline — mantém estado anterior
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { fetchSkins() }, [fetchSkins])

  const applySkin = useCallback(async (skin: SkinMeta) => {
    const target = deviceWidgets.find(w => w.type === skin.widget_type)
    if (!target) return
    try {
      await fetch(`${SERVER_URL}/api/skins/${skin.id}/apply`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ widget_id: target.id }),
      })
      // layout atualiza via config_update (socket) — nada a fazer aqui
    } catch { /* noop */ }
  }, [deviceWidgets])

  const deleteSkin = useCallback(async (skin: SkinMeta) => {
    try {
      await fetch(`${SERVER_URL}/api/skins/${skin.id}`, { method: 'DELETE' })
      setSkins(prev => prev.filter(s => s.id !== skin.id))
    } catch { /* noop */ }
  }, [])

  const clearSkin = useCallback(async (widgetId: string) => {
    try {
      await fetch(`${SERVER_URL}/api/skins/clear`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ widget_id: widgetId }),
      })
      // layout volta ao nativo via config_update (socket)
    } catch { /* noop */ }
  }, [])

  // Widgets do layout que suportam skin — media_player/system_monitor são
  // singletons (0–1); button_grid não é (vários decks podem coexistir), então
  // "target" no card de skin pega só o primeiro — aplicar num deck específico
  // quando há mais de um ainda depende do chat.
  const skinnable = deviceWidgets.filter(w => w.type === 'media_player' || w.type === 'system_monitor' || w.type === 'button_grid')

  const counts = {
    all: skins.length,
    media_player: skins.filter(s => s.widget_type === 'media_player').length,
    system_monitor: skins.filter(s => s.widget_type === 'system_monitor').length,
    button_grid: skins.filter(s => s.widget_type === 'button_grid').length,
  }
  const visible = filter === 'all' ? skins : skins.filter(s => s.widget_type === filter)

  const FILTERS: { key: FilterKey; label: string }[] = [
    { key: 'all', label: `Todas (${counts.all})` },
    { key: 'media_player', label: `Mídia (${counts.media_player})` },
    { key: 'system_monitor', label: `Monitor (${counts.system_monitor})` },
    { key: 'button_grid', label: `Deck (${counts.button_grid})` },
  ]

  return (
    <div className="nexus-scroll" style={{ flex: 1, overflowY: 'auto', padding: 24, background: T.bg, display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', animation: 'msgIn 460ms cubic-bezier(0.16,1,0.3,1) both' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 'calc(14px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1, display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ width: 6, height: 6, borderRadius: '50%', background: T.violet2, boxShadow: `0 0 7px ${T.violet2}` }} />
            Galeria de Skins
          </h2>
          <p style={{ margin: '4px 0 0 14px', fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3 }}>
            Temas visuais para widgets de mídia, monitor e decks — preview ao vivo, aplique no device.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          {FILTERS.map(f => {
            const on = filter === f.key
            return (
              <button
                key={f.key}
                onClick={() => setFilter(f.key)}
                className="nav-btn"
                style={{
                  padding: '5px 11px', borderRadius: 8, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: on ? 600 : 400,
                  background: on ? T.violetG : T.s2, color: on ? T.violet2 : T.t3,
                  border: `1px solid ${on ? T.borderV : T.border}`, cursor: 'pointer',
                }}
              >
                {f.label}
              </button>
            )
          })}
        </div>
      </div>

      {/* Widgets do layout — estado da skin + restaurar nativo */}
      {skinnable.length > 0 && (
        <div className="widget-card" style={{
          background: T.s1, border: `1px solid ${T.border}`, borderRadius: 12, padding: '12px 14px',
          display: 'flex', flexDirection: 'column', gap: 10,
          animation: 'msgIn 460ms cubic-bezier(0.16,1,0.3,1) both', animationDelay: '40ms',
        }}>
          <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3, letterSpacing: '0.06em', textTransform: 'uppercase' }}>No layout</span>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
            {skinnable.map(w => {
              const hasSkin = Boolean((w as { _skin_html?: string })._skin_html)
              const accent = T[TYPE_ACCENT[w.type] ?? 'violet'] as string
              return (
                <div key={w.id} style={{
                  display: 'flex', alignItems: 'center', gap: 9, padding: '6px 8px 6px 11px',
                  borderRadius: 9, background: T.s2, border: `1px solid ${T.border}`,
                }}>
                  <span style={{ width: 6, height: 6, borderRadius: '50%', background: hasSkin ? accent : T.t4, boxShadow: hasSkin ? `0 0 6px ${accent}` : 'none', flexShrink: 0 }} />
                  <span style={{ fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t2 }}>{w.label ?? TYPE_LABEL[w.type] ?? w.type}</span>
                  <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', fontFamily: T.sans, color: hasSkin ? accent : T.t4 }}>{hasSkin ? 'skin ativa' : 'nativo'}</span>
                  <button
                    onClick={() => clearSkin(w.id)}
                    disabled={!hasSkin}
                    title={hasSkin ? 'Voltar ao tema nativo do componente' : 'Já está no tema nativo'}
                    className="nav-btn"
                    style={{
                      marginLeft: 2, padding: '4px 9px', borderRadius: 7, fontSize: 'calc(10px * var(--ui-scale, 1))', fontWeight: 600,
                      background: hasSkin ? T.s4 : 'transparent',
                      border: `1px solid ${hasSkin ? T.border : 'transparent'}`,
                      color: hasSkin ? T.t2 : T.t4, cursor: hasSkin ? 'pointer' : 'not-allowed',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    Restaurar nativo
                  </button>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* Conteúdo */}
      {loading ? (
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 9, color: T.t3 }}>
          <span style={{ width: 7, height: 7, borderRadius: '50%', background: T.violet2, boxShadow: `0 0 8px ${T.violet2}`, animation: 'pulseA 1.5s infinite' }} />
          <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))' }}>Carregando skins…</span>
        </div>
      ) : visible.length === 0 ? (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 8, color: T.t3, animation: 'msgIn 400ms ease both' }}>
          <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))' }}>{skins.length === 0 ? 'Nenhuma skin salva ainda.' : 'Nenhuma skin neste filtro.'}</span>
          {skins.length === 0 && (
            <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t4 }}>Peça ao Nexus no chat: <span style={{ fontFamily: T.sans, color: T.t3 }}>"crie uma skin neon pro player"</span> e salve-a aqui.</span>
          )}
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: 16 }}>
          {visible.map((skin, i) => (
            <SkinCard
              key={skin.id}
              skin={skin}
              html={htmls[skin.id]}
              target={deviceWidgets.find(w => w.type === skin.widget_type)}
              onApply={applySkin}
              onDelete={deleteSkin}
              onSelect={setDetail}
              T={T}
              delay={Math.min(i, 8) * 45}
            />
          ))}
        </div>
      )}

      {detail && (
        <SkinDetailModal
          skin={detail}
          html={htmls[detail.id]}
          T={T}
          onClose={() => setDetail(null)}
        />
      )}
    </div>
  )
}
