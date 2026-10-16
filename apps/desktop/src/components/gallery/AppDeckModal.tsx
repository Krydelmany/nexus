import { useEffect, useMemo, useRef, useState } from 'react'
import { WIDGET_SIZE_DIMENSIONS, type WidgetSize } from 'shared-types'
import type { QuickAction, QuickActionResult } from '../../types/desktop'
import { useTheme } from '../../contexts/ThemeContext'
import { SERVER_URL } from '../../config'
import {
  forEachLimit,
  loadAppIcon,
  type AppIcon,
} from '../../utils/appIcon'
import { WIDGET_SIZE_LABELS } from '../widget-studio/widgetCatalog'

/**
 * AppDeckModal — monta um deck de programas (Tier 2) a partir do catálogo real
 * de apps instalados (GET /api/apps, app_discovery.py). Cada botão dispara
 * `app.open` com o NOME do app — o backend resolve contra o catálogo curado,
 * nunca executa caminho vindo do frontend/LLM.
 */

const MAX_APPS = 8
const ERROR_RED = '#FF453A'

// Emojis por palavra-chave — puro açúcar visual; fallback genérico cobre o resto.
const APP_EMOJI: [RegExp, string][] = [
  [/spotify|music|deezer|tidal/i, '🎵'],
  [/discord|slack|teams|telegram|whatsapp/i, '💬'],
  [/chrome|edge|firefox|opera|brave|navegador/i, '🌐'],
  [/steam|epic|xbox|riot|battle\.?net|jogo|game/i, '🎮'],
  [/visual studio|vs ?code|\bcode\b|intellij|pycharm|rider/i, '💻'],
  [/word\b/i, '📝'],
  [/excel/i, '📊'],
  [/powerpoint/i, '📽️'],
  [/notepad|bloco de notas|obsidian|notion/i, '🗒️'],
  [/terminal|powershell|cmd|prompt/i, '⌨️'],
  [/calculadora|calculator/i, '🧮'],
  [/foto|photo|paint|gimp|photoshop/i, '🖼️'],
  [/obs|streamlabs/i, '🎥'],
  [/mail|outlook|gmail/i, '✉️'],
]

function emojiFor(name: string): string {
  for (const [re, emoji] of APP_EMOJI) {
    if (re.test(name)) return emoji
  }
  return '🚀'
}

type CatalogApp = { name: string; slug: string }

type CatalogState =
  | { phase: 'loading' }
  | { phase: 'error'; message: string }
  | { phase: 'ready'; apps: CatalogApp[] }

export function AppDeckModal({ onClose, onAdd, isGenerating }: {
  onClose: () => void
  onAdd: (qa: QuickAction, label: string, size: WidgetSize) => Promise<QuickActionResult>
  isGenerating: boolean
}) {
  const { T } = useTheme()
  const [catalog, setCatalog] = useState<CatalogState>({ phase: 'loading' })
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<string[]>([])
  const [deckLabel, setDeckLabel] = useState('Programas')
  const [size, setSize] = useState<WidgetSize>('large')
  const sizeTouched = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Ícones reais carregados sob demanda (4 por vez) — a lista abre na hora com o
  // emoji e cada linha troca para a imagem (PNG 64×64 normalizado) quando chega.
  const [icons, setIcons] = useState<Record<string, AppIcon>>({})

  const loadCatalog = async () => {
    setCatalog({ phase: 'loading' })
    try {
      const res = await fetch(`${SERVER_URL}/api/apps`)
      if (!res.ok) throw new Error(`Servidor respondeu ${res.status}`)
      const data = await res.json()
      const apps: CatalogApp[] = (data.apps ?? []).map((a: { name: string; slug?: string }) => ({
        name: a.name,
        // Backend antigo (sem slug) cai no próprio nome — o ícone só não carrega.
        slug: a.slug || a.name,
      }))
      setCatalog({ phase: 'ready', apps })
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Erro desconhecido'
      setCatalog({ phase: 'error', message: msg })
    }
  }

  useEffect(() => { loadCatalog() }, [])

  useEffect(() => {
    if (catalog.phase !== 'ready') return
    let cancelled = false
    void forEachLimit(catalog.apps, 4, async app => {
      const icon = await loadAppIcon(app.slug)
      if (!icon || cancelled) return
      setIcons(prev => (prev[app.slug] ? prev : { ...prev, [app.slug]: icon }))
    })
    return () => { cancelled = true }
  }, [catalog])

  const filtered = useMemo(() => {
    if (catalog.phase !== 'ready') return []
    const q = query.trim().toLowerCase()
    if (!q) return catalog.apps
    return catalog.apps.filter(app => app.name.toLowerCase().includes(q))
  }, [catalog, query])

  const toggle = (name: string) => {
    setError(null)
    setSelected(prev => {
      if (prev.includes(name)) return prev.filter(n => n !== name)
      if (prev.length >= MAX_APPS) return prev
      const next = [...prev, name]
      // Sugestão automática: 5+ botões não cabem confortáveis num deck 'large'.
      if (!sizeTouched.current && next.length > 4) setSize('screen')
      return next
    })
  }

  const handleAdd = async () => {
    if (busy || selected.length === 0) return
    setBusy(true)
    setError(null)
    try {
      const catalogApps = catalog.phase === 'ready' ? catalog.apps : []
      const buttons = await Promise.all(selected.map(async name => {
        const app = catalogApps.find(a => a.name === name)
        let icon: AppIcon | undefined = app ? icons[app.slug] : undefined
        if (!icon && app) {
          // Ícone ainda não carregou na lista (usuário clicou rápido) — busca agora.
          icon = (await loadAppIcon(app.slug)) ?? undefined
        }
        return {
          label: name,
          command: 'app.open',
          args: { app: name },
          icon: emojiFor(name),
          // PNG 64×64 normalizado (o backend valida e aceita data:image/).
          ...(icon?.dataUrl ? { icon_b64: icon.dataUrl } : {}),
          ...(icon?.accent ? { accent: icon.accent } : {}),
        }
      }))
      const qa: QuickAction = {
        namespace: 'controls',
        action: 'deck_create',
        args: {
          label: deckLabel.trim() || 'Programas',
          buttons,
        },
      }
      const result = await onAdd(qa, deckLabel.trim() || 'Programas', size)
      if (result.status === 'success') {
        onClose()
      } else {
        setError(result.message ?? 'Não foi possível criar o deck.')
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Erro ao montar o deck.')
    } finally {
      setBusy(false)
    }
  }

  const inputStyle = {
    background: T.s2, border: `1px solid ${T.border}`, borderRadius: 8,
    // Sem outline inline: estilo inline ganha de qualquer regra de folha e mataria o
    // :focus-visible global de index.css. O anel é desenhado pela regra global.
    padding: '7px 10px', fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t1, width: '100%',
  } as const

  const dialogRef = useRef<HTMLDivElement>(null)
  const returnFocusRef = useRef<HTMLElement | null>(null)
  const busyRef = useRef(busy)

  useEffect(() => {
    busyRef.current = busy
  }, [busy])

  // Mesmo contrato dos outros diálogos: foco inicial, Tab preso, Escape fecha
  // e o foco volta para quem abriu.
  useEffect(() => {
    returnFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const focusableSelector = 'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
    const frame = requestAnimationFrame(() => dialogRef.current?.querySelector<HTMLElement>(focusableSelector)?.focus())
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        if (!busyRef.current) onClose()
        return
      }
      if (event.key !== 'Tab') return
      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(focusableSelector)
      if (!focusable?.length) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('keydown', handleKeyDown)
      requestAnimationFrame(() => returnFocusRef.current?.focus())
    }
  }, [onClose])

  return (
    <div
      style={{
        position: 'fixed', inset: 0, zIndex: 50, display: 'flex',
        alignItems: 'center', justifyContent: 'center',
        background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)',
        overscrollBehavior: 'contain',
      }}
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="app-deck-title"
        onClick={e => e.stopPropagation()}
        style={{
          width: 440, maxHeight: '82vh', display: 'flex', flexDirection: 'column', gap: 12,
          background: T.bg, border: `1px solid ${T.borderV}`, borderRadius: 14, padding: 18,
          animation: 'msgInSpring 320ms cubic-bezier(0.16,1,0.3,1) both',
        }}
      >
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <h3 id="app-deck-title" style={{ margin: 0, fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1 }}>
            Deck de Programas
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fechar deck de programas"
            className="nav-btn"
            style={{ background: 'none', border: 'none', color: T.t3, cursor: 'pointer', padding: 4 }}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
        <p style={{ margin: 0, fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, lineHeight: 1.45 }}>
          Escolha até {MAX_APPS} programas instalados. Cada botão usa o ícone real do app e abre direto do dispositivo.
        </p>

        {/* Nome + tamanho */}
        <div style={{ display: 'flex', gap: 10 }}>
          <div style={{ flex: 1 }}>
            <label htmlFor="app-deck-name" style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3, display: 'block', marginBottom: 4 }}>Nome do deck</label>
            <input
              id="app-deck-name"
              name="deck_name"
              autoComplete="off"
              value={deckLabel}
              onChange={e => setDeckLabel(e.target.value)}
              maxLength={24}
              style={inputStyle}
            />
          </div>
          <div>
            <span id="app-deck-size-label" style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3, display: 'block', marginBottom: 4 }}>Tamanho</span>
            <div role="group" aria-labelledby="app-deck-size-label" style={{ display: 'flex', gap: 5 }}>
              {(['large', 'screen'] as WidgetSize[]).map(s => (
                <button
                  key={s}
                  type="button"
                  aria-pressed={size === s}
                  onClick={() => { sizeTouched.current = true; setSize(s) }}
                  style={{
                    fontSize: 'calc(10px * var(--ui-scale, 1))', fontFamily: T.sans, padding: '7px 10px', borderRadius: 8,
                    background: size === s ? T.violetG : T.s2,
                    color: size === s ? T.violet2 : T.t3,
                    border: `1px solid ${size === s ? T.borderV : T.border}`,
                    cursor: 'pointer',
                  }}
                >
                  {`${WIDGET_SIZE_LABELS[s]} ${WIDGET_SIZE_DIMENSIONS[s].cols}×${WIDGET_SIZE_DIMENSIONS[s].rows}`}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Busca */}
        <input
          aria-label="Buscar programa"
          name="deck_search"
          autoComplete="off"
          value={query}
          onChange={e => setQuery(e.target.value)}
          placeholder="Buscar programa…"
          style={inputStyle}
        />

        {/* Lista do catálogo */}
        <div className="nexus-scroll" style={{
          flex: 1, minHeight: 120, overflowY: 'auto', display: 'flex', flexDirection: 'column',
          gap: 2, border: `1px solid ${T.border}`, borderRadius: 10, padding: 6, background: T.s1,
        }}>
          {catalog.phase === 'loading' && (
            <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, padding: 10 }}>Carregando catálogo de apps…</span>
          )}
          {catalog.phase === 'error' && (
            <div style={{ padding: 10, display: 'flex', flexDirection: 'column', gap: 8 }}>
              <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: ERROR_RED }}>Falha ao carregar o catálogo: {catalog.message}</span>
              <button onClick={loadCatalog} className="nav-btn" style={{
                alignSelf: 'flex-start', fontSize: 'calc(11px * var(--ui-scale, 1))', padding: '5px 10px', borderRadius: 7,
                background: T.s2, color: T.t2, border: `1px solid ${T.border}`, cursor: 'pointer',
              }}>
                Tentar de novo
              </button>
            </div>
          )}
          {catalog.phase === 'ready' && filtered.length === 0 && (
            <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, padding: 10 }}>
              {catalog.apps.length === 0
                ? 'Nenhum app no catálogo do sistema.'
                : 'Nenhum programa bate com a busca.'}
            </span>
          )}
          {catalog.phase === 'ready' && filtered.map(app => {
            const isSelected = selected.includes(app.name)
            const atCap = !isSelected && selected.length >= MAX_APPS
            const icon = icons[app.slug]
            return (
              <button
                key={app.slug}
                onClick={() => toggle(app.name)}
                disabled={atCap}
                style={{
                  display: 'flex', alignItems: 'center', gap: 8, textAlign: 'left',
                  padding: '6px 8px', borderRadius: 7, fontSize: 'calc(12px * var(--ui-scale, 1))',
                  background: isSelected ? T.violetG : 'transparent',
                  color: isSelected ? T.violet2 : T.t2,
                  border: `1px solid ${isSelected ? T.borderV : 'transparent'}`,
                  cursor: atCap ? 'not-allowed' : 'pointer',
                  opacity: atCap ? 0.4 : 1,
                }}
              >
                <span style={{
                  width: 20, height: 20, flexShrink: 0, display: 'inline-flex',
                  alignItems: 'center', justifyContent: 'center',
                }}>
                  {icon
                    ? <img src={icon.dataUrl} alt="" width={18} height={18} style={{ display: 'block', objectFit: 'contain' }} />
                    : <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))' }}>{emojiFor(app.name)}</span>}
                </span>
                <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{app.name}</span>
                {isSelected && <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))' }}>✓</span>}
              </button>
            )
          })}
        </div>

        {/* Rodapé */}
        {error && <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: ERROR_RED }}>✗ {error}</span>}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 'calc(10.5px * var(--ui-scale, 1))', color: T.t3, flex: 1 }}>
            {selected.length}/{MAX_APPS} selecionados{selected.length > 4 ? ': decks com 5+ botões ficam melhores em tela cheia' : ''}
          </span>
          <button
            onClick={handleAdd}
            disabled={busy || isGenerating || selected.length === 0}
            className="nav-btn"
            style={{
              padding: '8px 16px', borderRadius: 9, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600,
              background: T.violetG, color: T.violet2, border: `1px solid ${T.borderV}`,
              cursor: busy || isGenerating || selected.length === 0 ? 'not-allowed' : 'pointer',
              opacity: busy || isGenerating || selected.length === 0 ? 0.5 : 1,
            }}
          >
            {busy ? 'Adicionando…' : '+ Adicionar deck'}
          </button>
        </div>
      </div>
    </div>
  )
}
