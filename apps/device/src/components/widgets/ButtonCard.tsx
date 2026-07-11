/**
 * ButtonCard — card de botão físico/tátil reutilizável.
 *
 * Visual compartilhado entre o `ButtonWidget` (botão único) e o `ButtonGridWidget`
 * (deck estilo Stream Deck). Estética: contorno completo e espesso na cor de acento
 * (nosso design system, não uma cor fixa), cantos bem arredondados, preenchimento
 * escuro chapado — conteúdo centralizado, com feedback de pressão (scale).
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

  // Escala de fontes/alvos guiada pelo perfil ativo (acessibilidade nativa)
  const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`

  // Flash de fundo na cor do acento durante o toque — junto com o scale da
  // .touchable, dá o feedback físico do "apertar" (fundo volta a ser limpo).
  const flashOn = (e: React.PointerEvent<HTMLButtonElement>) => {
    e.currentTarget.style.background = `color-mix(in srgb, ${accentColor} 14%, var(--surface-1))`
  }
  const flashOff = (e: React.PointerEvent<HTMLButtonElement>) => {
    e.currentTarget.style.background = 'var(--surface-1)'
  }

  return (
    <button
      onClick={onPress}
      onPointerDown={flashOn}
      onPointerUp={flashOff}
      onPointerLeave={flashOff}
      onPointerCancel={flashOff}
      className="widget-card touchable"
      style={{
        position: 'relative',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        width: '100%',
        height: '100%',
        minHeight: 0,
        minWidth: 0,
        gap: 8,
        padding: 14,
        background: 'var(--surface-1)',
        border: `2px solid ${accentColor}`,
        textAlign: 'center',
        overflow: 'hidden',
        // Inclui o transform da .touchable — transition inline sobrescreve a
        // da classe, então os dois precisam estar declarados juntos aqui.
        transition: 'transform 120ms cubic-bezier(0.22, 1, 0.36, 1), background 140ms ease',
      }}
    >
      {icon && (
        <span style={{ fontSize: S(28), lineHeight: 1, flexShrink: 0 }}>{icon}</span>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2, width: '100%', minWidth: 0 }}>
        <span
          style={{
            color: 'var(--text-primary)',
            fontFamily: 'var(--font-sans)',
            fontSize: S(14),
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
              fontSize: S(9),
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
