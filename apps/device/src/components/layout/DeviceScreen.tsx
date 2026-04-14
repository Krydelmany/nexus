import type { DeviceLayout, ActionPayload, HtmlWidget } from 'shared-types'
import { WidgetRenderer } from '../widgets/WidgetRenderer'

type DeviceScreenProps = {
  layout: DeviceLayout | null
  connected: boolean
  onAction: (action: ActionPayload) => void
  onConfigEdit: (widget: HtmlWidget) => void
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

export function DeviceScreen({ layout, connected, onAction, onConfigEdit }: DeviceScreenProps) {
  const columns = layout?.columns || 2
  const rows = layout?.rows || 4

  return (
    <div className="flex flex-col h-screen" style={{ background: 'var(--bg)' }}>

      {/* Widget grid */}
      <div className="flex-1 overflow-y-auto nexus-scroll p-3">
        {!layout || layout.widgets.length === 0 ? (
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
                    background: 'linear-gradient(135deg, rgba(124, 110, 240, 0.12) 0%, rgba(124, 110, 240, 0.04) 100%)',
                    border: '1px solid rgba(124, 110, 240, 0.15)',
                    borderRadius: 12,
                    padding: '12px 28px',
                    cursor: 'pointer',
                    letterSpacing: '0.02em',
                    backdropFilter: 'blur(8px)',
                    WebkitBackdropFilter: 'blur(8px)',
                    boxShadow: '0 0 20px rgba(124, 110, 240, 0.06), inset 0 1px 0 rgba(255,255,255,0.04)',
                    transition: 'all 200ms ease',
                    position: 'relative',
                    overflow: 'hidden',
                  }}
                  onMouseEnter={e => {
                    e.currentTarget.style.background = 'linear-gradient(135deg, rgba(124, 110, 240, 0.2) 0%, rgba(124, 110, 240, 0.08) 100%)'
                    e.currentTarget.style.borderColor = 'rgba(124, 110, 240, 0.3)'
                    e.currentTarget.style.boxShadow = '0 0 30px rgba(124, 110, 240, 0.12), inset 0 1px 0 rgba(255,255,255,0.06)'
                    e.currentTarget.style.transform = 'translateY(-1px)'
                  }}
                  onMouseLeave={e => {
                    e.currentTarget.style.background = 'linear-gradient(135deg, rgba(124, 110, 240, 0.12) 0%, rgba(124, 110, 240, 0.04) 100%)'
                    e.currentTarget.style.borderColor = 'rgba(124, 110, 240, 0.15)'
                    e.currentTarget.style.boxShadow = '0 0 20px rgba(124, 110, 240, 0.06), inset 0 1px 0 rgba(255,255,255,0.04)'
                    e.currentTarget.style.transform = 'translateY(0)'
                  }}
                  onMouseDown={e => {
                    e.currentTarget.style.transform = 'translateY(1px) scale(0.98)'
                    e.currentTarget.style.boxShadow = '0 0 10px rgba(124, 110, 240, 0.04), inset 0 2px 4px rgba(0,0,0,0.3)'
                  }}
                  onMouseUp={e => {
                    e.currentTarget.style.transform = 'translateY(-1px)'
                    e.currentTarget.style.boxShadow = '0 0 30px rgba(124, 110, 240, 0.12), inset 0 1px 0 rgba(255,255,255,0.06)'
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
        ) : (
          <div
            className="grid gap-2.5 h-full"
            style={{
              gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
              gridAutoRows: 'minmax(128px, auto)',
              alignContent: 'start',
            }}
          >
            {layout.widgets.map((w, idx) => (
              <WidgetRenderer
                key={w.id || idx}
                widget={w}
                onAction={onAction}
                layoutColumns={columns}
                onConfigEdit={onConfigEdit}
                enterIndex={idx}
              />
            ))}
          </div>
        )}
      </div>

      {/* Status bar */}
      <div
        className="flex items-center justify-between px-4 shrink-0"
        style={{
          height: 36,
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