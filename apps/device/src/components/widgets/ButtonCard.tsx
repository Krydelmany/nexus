/**
 * ButtonCard — card de botão físico/tátil reutilizável.
 *
 * Visual compartilhado entre o `ButtonWidget` (botão único) e o `ButtonGridWidget`
 * (deck estilo Stream Deck). Estética: superfície fosca, borda esquerda de acento,
 * ícone no topo + label/sublabel embaixo, com feedback de pressão (scale).
 *
 * Sempre dispara `onPress` — quem monta o card decide qual ação real chamar.
 */
export function ButtonCard({
  icon,
  label,
  sublabel,
  accent,
  onPress,
}: {
  icon?: string
  label: string
  sublabel?: string
  accent?: string
  onPress: () => void
}) {
  const accentColor = accent || 'var(--accent)'

  const resetScale = (e: React.PointerEvent<HTMLButtonElement>) => {
    e.currentTarget.style.transform = 'scale(1)'
  }

  return (
    <button
      onClick={onPress}
      onPointerDown={e => { e.currentTarget.style.transform = 'scale(0.96)' }}
      onPointerUp={resetScale}
      onPointerLeave={resetScale}
      onPointerCancel={resetScale}
      className="widget-card"
      style={{
        position: 'relative',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'flex-start',
        justifyContent: 'center',
        width: '100%',
        height: '100%',
        minHeight: 0,
        minWidth: 0,
        gap: 10,
        padding: 14,
        borderRadius: 16,
        background: 'linear-gradient(160deg, var(--surface-2) 0%, var(--surface-1) 100%)',
        border: '1px solid rgba(255,255,255,0.06)',
        borderLeft: `3px solid ${accentColor}`,
        boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.05), 0 2px 12px rgba(0,0,0,0.25)',
        cursor: 'pointer',
        textAlign: 'left',
        overflow: 'hidden',
        WebkitTapHighlightColor: 'transparent',
        userSelect: 'none',
        transition: 'transform 110ms ease, background 140ms ease',
      }}
    >
      {icon && (
        <span style={{ fontSize: 28, lineHeight: 1, flexShrink: 0 }}>{icon}</span>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 2, width: '100%', minWidth: 0 }}>
        <span
          style={{
            color: 'var(--text-primary)',
            fontFamily: 'var(--font-sans)',
            fontSize: 14,
            fontWeight: 700,
            letterSpacing: '0.01em',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            maxWidth: '100%',
          }}
        >
          {label}
        </span>
        {sublabel && (
          <span
            style={{
              color: 'var(--text-tertiary)',
              fontFamily: 'var(--font-mono)',
              fontSize: 9,
              fontWeight: 500,
              textTransform: 'uppercase',
              letterSpacing: '0.06em',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              maxWidth: '100%',
            }}
          >
            {sublabel}
          </span>
        )}
      </div>
    </button>
  )
}
