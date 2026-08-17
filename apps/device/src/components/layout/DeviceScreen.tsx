import { useEffect, useRef, useState } from 'react'
import type { DeviceLayout, ActionPayload, HtmlWidget, HtmlWidgetState, Widget } from 'shared-types'
import { GRID_GEOMETRY } from 'shared-types'
import { WidgetRenderer } from '../widgets/WidgetRenderer'
import type { ActionFeedback } from '../../hooks/useDeviceController'

type DeviceScreenProps = {
  layout: DeviceLayout | null
  connected: boolean
  feedback?: ActionFeedback | null
  pendingWidget?: { namespace: string } | null
  onAction: (action: ActionPayload) => void
  onConfigEdit: (widget: HtmlWidget) => void
  onHtmlStateSave: (widgetId: string, state: HtmlWidgetState) => void
}

// Card skeleton mostrado enquanto uma quick action com I/O lento (ex: weather)
// ainda não devolveu o widget real — some no próximo config_update.
// Proporções para a célula de 100px de altura (GRID_GEOMETRY.ROW_HEIGHT).
function SkeletonCard({ columns }: { columns: number }) {
  return (
    <div
      className="widget-enter"
      style={{ gridColumn: `span ${Math.min(2, columns)}`, height: '100%' }}
    >
      <div
        className="art-shimmer h-full rounded-[26px]"
        style={{ position: 'relative', background: 'var(--surface-1)', padding: '12px 14px' }}
      >
        <div style={{ width: '38%', height: 8, borderRadius: 4, background: 'var(--surface-3)' }} />
        <div style={{ width: '55%', height: 20, borderRadius: 6, background: 'var(--surface-3)', marginTop: 10 }} />
        <div style={{ display: 'flex', gap: 6, marginTop: 12 }}>
          <div style={{ flex: 1, height: 22, borderRadius: 6, background: 'var(--surface-2)' }} />
          <div style={{ flex: 1, height: 22, borderRadius: 6, background: 'var(--surface-2)' }} />
          <div style={{ flex: 1, height: 22, borderRadius: 6, background: 'var(--surface-2)' }} />
        </div>
      </div>
    </div>
  )
}

function NexusLogo() {
  const NODES = [0, 60, 120, 180, 240, 300]
  const c = 'var(--text-disabled)'
  const R = 9

  return (
    <div className="relative flex items-center justify-center" style={{ width: 72, height: 72 }}>
      {/* Background radial glow */}
      <div
        style={{
          position: 'absolute',
          inset: -20,
          borderRadius: '50%',
          background: 'radial-gradient(circle, var(--accent) 0%, transparent 70%)',
          animation: 'logoGlow 4s ease-in-out infinite',
        }}
      />

      {/* Orbit ring */}
      <svg width="72" height="72" viewBox="0 0 72 72" style={{ position: 'absolute' }}>
        <circle
          cx="36" cy="36" r="30"
          fill="none"
          stroke="var(--text-disabled)"
          strokeWidth="0.5"
          strokeDasharray="4 8"
          opacity="0.25"
          style={{
            transformOrigin: '36px 36px',
            animation: 'logoOrbit 30s linear infinite',
          }}
        />
      </svg>

      {/* Main logo */}
      <svg width="48" height="48" viewBox="0 0 24 24" fill="none" style={{ overflow: 'visible', position: 'relative' }}>
        {/* Connecting lines */}
        {NODES.map((deg, i) => {
          const a = (deg * Math.PI) / 180
          const x = 12 + R * Math.cos(a)
          const y = 12 + R * Math.sin(a)
          return (
            <line
              key={`l${i}`}
              x1="12" y1="12" x2={x} y2={y}
              stroke={c}
              strokeWidth="0.6"
              style={{ animation: `logoLineIdle 3.5s ease-in-out ${i * 0.5}s infinite` }}
            />
          )
        })}

        {/* Peripheral nodes */}
        {NODES.map((deg, i) => {
          const a = (deg * Math.PI) / 180
          const x = 12 + R * Math.cos(a)
          const y = 12 + R * Math.sin(a)
          const r = i % 2 === 0 ? 1.5 : 1.1
          return (
            <circle
              key={`n${i}`}
              cx={x} cy={y} r={r}
              fill={c}
              style={{ animation: `logoNodeIdle 3.5s ease-in-out ${i * 0.5}s infinite` }}
            />
          )
        })}

        {/* Center node */}
        <circle
          cx="12" cy="12" r="2.5"
          fill={c}
          style={{ animation: 'logoCenterIdle 3.5s ease-in-out infinite' }}
        />
      </svg>
    </div>
  )
}

export function DeviceScreen({
  layout,
  connected,
  feedback,
  pendingWidget,
  onAction,
  onConfigEdit,
  onHtmlStateSave,
}: DeviceScreenProps) {
  const columns = layout?.columns || 2
  const rows = layout?.rows || GRID_GEOMETRY.ROWS

  // Animação de saída no "limpar tudo": quando o layout esvazia, os widgets
  // antigos ficam montados por um instante saindo em stagger (classe widget-exit)
  // antes do empty state aparecer — sem isto o grid some num corte seco.
  const [exiting, setExiting] = useState<{ widgets: Widget[], columns: number, rows: number } | null>(null)
  const prevWidgetsRef = useRef<Widget[]>([])
  const prevColumnsRef = useRef(2)
  const prevRowsRef = useRef<number>(GRID_GEOMETRY.ROWS)

  useEffect(() => {
    const current = layout?.widgets ?? []
    if (current.length === 0 && prevWidgetsRef.current.length > 0) {
      setExiting({ widgets: prevWidgetsRef.current, columns: prevColumnsRef.current, rows: prevRowsRef.current })
      const total = 380 + prevWidgetsRef.current.length * 40
      const t = setTimeout(() => setExiting(null), total)
      prevWidgetsRef.current = []
      return () => clearTimeout(t)
    }
    if (current.length > 0) {
      setExiting(null) // widgets novos chegaram no meio da saída — cancela
      prevWidgetsRef.current = current
      if (layout?.columns) prevColumnsRef.current = layout.columns
      if (layout?.rows) prevRowsRef.current = layout.rows
    }
  }, [layout])

  const isEmpty = !layout || layout.widgets.length === 0
  const showEmptyState = isEmpty && !exiting && !pendingWidget

  // Acento com transparência derivado do token — o tema do perfil ativo (que
  // sobrescreve --accent) passa a valer também no empty state, sem cor fixa.
  const accentMix = (pct: number) => `color-mix(in srgb, var(--accent) ${pct}%, transparent)`

  return (
    // theme: overrides de CSS vars do perfil ativo aplicados ao root — cascateiam para
    // todos os widgets NATIVOS via var(). (Widgets HTML em iframe recebem por injeção própria.)
    <div
      className="flex flex-col h-full"
      style={{ background: 'var(--bg)', ...((layout?.theme ?? {}) as React.CSSProperties) }}
    >

      {/* Widget grid — área fixa de 780×430 (GRID_GEOMETRY): a grade preenche a tela
          e NUNCA rola; p-2.5/gap-2.5 = PADDING/GAP 10px da geometria canônica */}
      <div className="flex-1 overflow-hidden p-2.5" style={{ minHeight: 0 }}>
        {showEmptyState ? (
          <div className="flex items-center justify-center h-full text-center">
            <div className="flex flex-col items-center gap-5">
              <NexusLogo />
              <div className="flex flex-col items-center gap-1.5">
                <p
                  className="text-[10px] font-medium tracking-wider uppercase"
                  style={{
                    color: 'var(--text-disabled)',
                    fontFamily: 'var(--font-mono)',
                    letterSpacing: '0.14em',
                  }}
                >
                  Nenhum widget ativo
                </p>
                <p
                  className="text-[12px]"
                  style={{
                    color: 'var(--text-disabled)',
                    fontFamily: 'var(--font-sans)',
                  }}
                >
                  Use o chat para adicionar widgets
                </p>
                <button
                  onClick={() => window.open('http://localhost:5174/', 'nexus-desktop')}
                  style={{
                    marginTop: 12,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: 8,
                    fontFamily: 'var(--font-sans)',
                    fontSize: 13,
                    fontWeight: 500,
                    color: 'var(--text-primary)',
                    background: `linear-gradient(135deg, ${accentMix(12)} 0%, ${accentMix(4)} 100%)`,
                    border: `1px solid ${accentMix(15)}`,
                    borderRadius: 12,
                    padding: '12px 28px',
                    cursor: 'pointer',
                    letterSpacing: '0.02em',
                    backdropFilter: 'blur(8px)',
                    WebkitBackdropFilter: 'blur(8px)',
                    boxShadow: `0 0 20px ${accentMix(6)}, inset 0 1px 0 rgba(255,255,255,0.04)`,
                    transition: 'all 200ms ease',
                    position: 'relative',
                    overflow: 'hidden',
                  }}
                  onMouseEnter={e => {
                    e.currentTarget.style.background = `linear-gradient(135deg, ${accentMix(20)} 0%, ${accentMix(8)} 100%)`
                    e.currentTarget.style.borderColor = accentMix(30)
                    e.currentTarget.style.boxShadow = `0 0 30px ${accentMix(12)}, inset 0 1px 0 rgba(255,255,255,0.06)`
                    e.currentTarget.style.transform = 'translateY(-1px)'
                  }}
                  onMouseLeave={e => {
                    e.currentTarget.style.background = `linear-gradient(135deg, ${accentMix(12)} 0%, ${accentMix(4)} 100%)`
                    e.currentTarget.style.borderColor = accentMix(15)
                    e.currentTarget.style.boxShadow = `0 0 20px ${accentMix(6)}, inset 0 1px 0 rgba(255,255,255,0.04)`
                    e.currentTarget.style.transform = 'translateY(0)'
                  }}
                  onMouseDown={e => {
                    e.currentTarget.style.transform = 'translateY(1px) scale(0.98)'
                    e.currentTarget.style.boxShadow = `0 0 10px ${accentMix(4)}, inset 0 2px 4px rgba(0,0,0,0.3)`
                  }}
                  onMouseUp={e => {
                    e.currentTarget.style.transform = 'translateY(-1px)'
                    e.currentTarget.style.boxShadow = `0 0 30px ${accentMix(12)}, inset 0 1px 0 rgba(255,255,255,0.06)`
                  }}
                >
                  {/* External link icon */}
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
                    <polyline points="15 3 21 3 21 9" />
                    <line x1="10" y1="14" x2="21" y2="3" />
                  </svg>
                  Abrir Desktop
                </button>
              </div>
            </div>
          </div>
        ) : isEmpty && exiting ? (
          // "Limpar tudo": widgets antigos saindo em stagger antes do empty state
          <div
            className="grid gap-2.5 h-full"
            style={{
              gridTemplateColumns: `repeat(${exiting.columns}, minmax(0, 1fr))`,
              gridTemplateRows: `repeat(${exiting.rows}, minmax(0, 1fr))`,
              pointerEvents: 'none',
            }}
          >
            {exiting.widgets.map((w, idx) => (
              <WidgetRenderer
                key={w.id || idx}
                widget={w}
                onAction={onAction}
                layoutColumns={exiting.columns}
                onConfigEdit={onConfigEdit}
                onHtmlStateSave={onHtmlStateSave}
                exitIndex={idx}
              />
            ))}
          </div>
        ) : (
          // rows>4 (layout legado) comprime as linhas em vez de estourar a tela
          <div
            className="grid gap-2.5 h-full"
            style={{
              gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
              gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))`,
            }}
          >
            {(layout?.widgets ?? []).map((w, idx) => (
              <WidgetRenderer
                key={w.id || idx}
                widget={w}
                onAction={onAction}
                layoutColumns={columns}
                onConfigEdit={onConfigEdit}
                onHtmlStateSave={onHtmlStateSave}
                enterIndex={idx}
                theme={layout?.theme}
              />
            ))}
            {pendingWidget && <SkeletonCard columns={columns} />}
          </div>
        )}
      </div>

      {/* Toast de resultado de ação global (abrir app, webhook, macro, perfil) —
          key por timestamp reanima mesmo quando duas mensagens iguais se seguem */}
      {feedback && (
        <div
          key={feedback.ts}
          style={{
            position: 'fixed',
            bottom: 48,
            left: '50%',
            transform: 'translateX(-50%)',
            zIndex: 150,
            display: 'flex',
            alignItems: 'center',
            gap: 8,
            padding: '9px 16px',
            borderRadius: 999,
            background: 'rgba(17,17,19,0.92)',
            backdropFilter: 'blur(16px)',
            WebkitBackdropFilter: 'blur(16px)',
            border: `1px solid ${feedback.status === 'error' ? 'rgba(239,68,68,0.35)' : 'rgba(34,197,94,0.35)'}`,
            boxShadow: '0 8px 32px rgba(0,0,0,0.5)',
            animation: 'toastIn 0.35s cubic-bezier(0.16, 1, 0.3, 1) both',
            maxWidth: '80vw',
            pointerEvents: 'none',
          }}
        >
          <span
            style={{
              width: 6, height: 6, borderRadius: '50%', flexShrink: 0,
              background: feedback.status === 'error' ? 'var(--error)' : 'var(--success)',
              boxShadow: `0 0 8px ${feedback.status === 'error' ? 'var(--error)' : 'var(--success)'}`,
            }}
          />
          <span
            style={{
              fontFamily: 'var(--font-sans)',
              fontSize: 13,
              fontWeight: 500,
              color: 'var(--text-primary)',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {feedback.message}
          </span>
        </div>
      )}

      {/* Status bar */}
      <div
        className="flex items-center justify-between px-4 shrink-0"
        style={{
          height: GRID_GEOMETRY.STATUS_BAR_HEIGHT,
          borderTop: '1px solid rgba(255,255,255,0.05)',
          background: 'rgba(17,17,19,0.8)',
          backdropFilter: 'blur(8px)',
          WebkitBackdropFilter: 'blur(8px)',
        }}
      >
        <div className="flex items-center gap-2">
          {/* Connection dot with breathe instead of raw color */}
          <span
            className={connected ? 'indicator-breathe' : ''}
            style={{
              display: 'inline-block',
              width: 6,
              height: 6,
              borderRadius: '50%',
              background: connected ? 'var(--success)' : 'var(--text-disabled)',
              boxShadow: connected ? '0 0 6px var(--success)' : 'none',
              flexShrink: 0,
            }}
          />
          <span
            className="text-[10px] font-medium"
            style={{
              color: connected ? 'var(--text-tertiary)' : 'var(--text-disabled)',
              fontFamily: 'var(--font-mono)',
              letterSpacing: '0.06em',
            }}
          >
            {connected ? 'Nexus Core' : 'Offline'}
          </span>
        </div>

        {layout && (
          <span
            className="text-[10px]"
            style={{
              color: 'var(--text-disabled)',
              fontFamily: 'var(--font-mono)',
              letterSpacing: '0.04em',
            }}
          >
            {layout.widgets.length}w · {columns}×{rows}
          </span>
        )}
      </div>
    </div>
  )
}
