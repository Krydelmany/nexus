import { useRef } from 'react'

/**
 * ButtonCard — card de botão físico/tátil reutilizável.
 *
 * Visual compartilhado entre o `ButtonWidget` (botão único) e o `ButtonGridWidget`
 * (deck estilo Stream Deck). Segue a mesma gramática dos outros widgets nativos
 * (ver memória feedback-device-visual-grammar): borda hairline neutra, cor de
 * acento só no CONTEÚDO — aqui, o chip por trás do ícone — nunca na moldura do
 * card inteiro.
 *
 * Sempre dispara `onPress` — quem monta o card decide qual ação real chamar.
 */
export function ButtonCard({
  icon,
  label,
  sublabel,
  accent,
  onPress,
  density = 'comfortable',
}: {
  icon?: string
  label: string
  sublabel?: string
  accent?: string
  onPress: () => void
  density?: 'comfortable' | 'compact' | 'dense'
}) {
  const accentColor = accent || 'var(--accent)'
  const chipRef = useRef<HTMLSpanElement>(null)

  // Escala de fontes/alvos guiada pelo perfil ativo (acessibilidade nativa)
  const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`

  const chipRestBg = `color-mix(in srgb, ${accentColor} 14%, var(--surface-1))`
  const chipPressedBg = `color-mix(in srgb, ${accentColor} 28%, var(--surface-1))`
  const horizontal = density !== 'comfortable'
  const chipSize = density === 'dense' ? 24 : density === 'compact' ? 30 : 34
  const iconSize = density === 'dense' ? 15 : density === 'compact' ? 17 : 19

  // Flash no CHIP do ícone durante o toque (não no card inteiro) — junto com o
  // scale da .touchable, dá o feedback físico do "apertar" sem tingir o card.
  const flashOn = () => {
    if (chipRef.current) chipRef.current.style.background = chipPressedBg
  }
  const flashOff = () => {
    if (chipRef.current) chipRef.current.style.background = chipRestBg
  }

  return (
    <button
      onClick={onPress}
      onPointerDown={flashOn}
      onPointerUp={flashOff}
      onPointerLeave={flashOff}
      onPointerCancel={flashOff}
      className="widget-card touchable"
      data-density={density}
      style={{
        position: 'relative',
        display: 'flex',
        flexDirection: horizontal ? 'row' : 'column',
        alignItems: 'center',
        justifyContent: 'center',
        width: '100%',
        height: '100%',
        minHeight: 0,
        minWidth: 0,
        // Orçamento do deck 'large' (210px): 2 linhas internas → cards de ~100px
        gap: density === 'dense' ? 5 : density === 'compact' ? 7 : 5,
        padding: density === 'dense' ? '4px 6px' : density === 'compact' ? '6px 8px' : '8px 10px',
        background: 'var(--surface-1)',
        border: '1px solid rgba(255,255,255,0.07)',
        textAlign: 'center',
        overflow: 'hidden',
        transition: 'transform 120ms cubic-bezier(0.22, 1, 0.36, 1)',
      }}
    >
      {icon && (
        <span
          ref={chipRef}
          style={{
            width: S(chipSize),
            height: S(chipSize),
            borderRadius: density === 'dense' ? 8 : 10,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            flexShrink: 0,
            background: chipRestBg,
            transition: 'background 140ms ease',
          }}
        >
          <span style={{ fontSize: S(iconSize), lineHeight: 1 }}>{icon}</span>
        </span>
      )}

      <div style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: horizontal ? 'flex-start' : 'center',
        gap: density === 'dense' ? 0 : 2,
        width: horizontal ? 'auto' : '100%',
        flex: horizontal ? 1 : undefined,
        minWidth: 0,
        textAlign: horizontal ? 'left' : 'center',
      }}>
        <span
          style={{
            color: 'var(--text-primary)',
            fontFamily: 'var(--font-sans)',
            fontSize: S(density === 'dense' ? 11 : density === 'compact' ? 12 : 13),
            fontWeight: 700,
            lineHeight: 1.1,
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
              fontSize: S(density === 'dense' ? 7.5 : density === 'compact' ? 8 : 9),
              fontWeight: 500,
              lineHeight: 1.1,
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
