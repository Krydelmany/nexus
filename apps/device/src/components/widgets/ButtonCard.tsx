import { useRef, useState } from 'react'
import { S } from './widgetForm'

/**
 * ButtonCard — card de botão físico/tátil reutilizável.
 *
 * Visual compartilhado entre o `ButtonWidget` (botão único) e o `ButtonGridWidget`
 * (deck estilo Stream Deck). Segue a gramática dos widgets nativos: borda hairline
 * neutra, cor de acento só no CONTEÚDO — aqui, o chip por trás do ícone. Sem ícone,
 * o chip vira uma marca gravada com o monograma da ação (instrumento, não emoji).
 *
 * Quando o botão traz o ícone REAL do app (`iconB64`, extraído do sistema pelo
 * AppDeckModal), a imagem substitui o emoji e o chip assume o accent da marca do
 * programa — o deck fica "vestido" com o app. Imagem quebrada cai de volta para
 * emoji/monograma (nunca fica um buraco no card).
 *
 * Sempre dispara `onPress` — quem monta o card decide qual ação real chamar.
 */
export function ButtonCard({
  icon,
  iconB64,
  label,
  sublabel,
  accent,
  onPress,
  density = 'comfortable',
}: {
  icon?: string
  iconB64?: string
  label: string
  sublabel?: string
  accent?: string
  onPress: () => void
  density?: 'comfortable' | 'compact' | 'dense'
}) {
  const accentColor = accent || 'var(--accent)'
  const chipRef = useRef<HTMLSpanElement>(null)
  // Guarda QUAL src falhou (não um booleano): trocar o ícone já reabilita a
  // imagem sem effect de reset, que o react-hooks considera anti-pattern.
  const [failedSrc, setFailedSrc] = useState<string | null>(null)

  const showImage = Boolean(iconB64) && failedSrc !== iconB64
  // Ícone real ganha mais área que o emoji (a imagem respira), mas o chip segue
  // dentro do orçamento de altura do card (~100px no deck 'large').
  const chipSize = (density === 'dense' ? 24 : density === 'compact' ? 30 : 34) + (showImage ? 6 : 0)
  const chipRestBg = showImage
    ? `color-mix(in srgb, ${accentColor} 12%, var(--surface-2))`
    : `color-mix(in srgb, ${accentColor} 14%, var(--surface-1))`
  const chipPressedBg = showImage
    ? `color-mix(in srgb, ${accentColor} 26%, var(--surface-2))`
    : `color-mix(in srgb, ${accentColor} 30%, var(--surface-1))`
  const horizontal = density !== 'comfortable'
  const iconSize = density === 'dense' ? 15 : density === 'compact' ? 17 : 19
  const monogram = Array.from(label.trim())[0]?.toUpperCase() ?? '·'

  // Flash no CHIP durante o toque (não no card inteiro) — junto com o scale da
  // .touchable, dá o feedback físico do "apertar" sem tingir o card.
  const flashOn = () => {
    if (chipRef.current) {
      chipRef.current.style.background = chipPressedBg
      chipRef.current.style.borderColor = `color-mix(in srgb, ${accentColor} 55%, transparent)`
    }
  }
  const flashOff = () => {
    if (chipRef.current) {
      chipRef.current.style.background = chipRestBg
      chipRef.current.style.borderColor = `color-mix(in srgb, ${accentColor} 24%, transparent)`
    }
  }

  return (
    <button
      type="button"
      onClick={onPress}
      onPointerDown={flashOn}
      onPointerUp={flashOff}
      onPointerLeave={flashOff}
      onPointerCancel={flashOff}
      className="widget-card touchable"
      data-density={density}
      aria-label={label || sublabel || 'Ação'}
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
        gap: density === 'dense' ? 5 : density === 'compact' ? 7 : 6,
        padding: density === 'dense' ? '4px 6px' : density === 'compact' ? '6px 8px' : '8px 10px',
        background: 'var(--surface-1)',
        border: '1px solid rgba(255,255,255,0.07)',
        color: 'var(--text-primary)',
        font: 'inherit',
        textAlign: 'center',
        overflow: 'hidden',
      }}
    >
      {(showImage || icon || label) && (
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
            border: `1px solid color-mix(in srgb, ${accentColor} 24%, transparent)`,
            // Anel + halo na cor da marca só quando há imagem: o "casamento"
            // visual do deck com o programa.
            boxShadow: showImage
              ? `0 4px 14px color-mix(in srgb, ${accentColor} 14%, transparent)`
              : undefined,
            transition: 'background 140ms ease, border-color 140ms ease, box-shadow 180ms ease',
          }}
        >
          {showImage ? (
            <img
              src={iconB64}
              alt=""
              width={chipSize}
              height={chipSize}
              draggable={false}
              onError={() => setFailedSrc(iconB64 ?? null)}
              style={{
                width: '74%',
                height: '74%',
                display: 'block',
                objectFit: 'contain',
                pointerEvents: 'none',
                filter: 'drop-shadow(0 1px 2px rgba(0,0,0,0.45))',
                animation: 'iconIn 280ms var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)) both',
              }}
            />
          ) : icon ? (
            <span style={{ fontSize: S(iconSize), lineHeight: 1 }}>{icon}</span>
          ) : (
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: S(density === 'dense' ? 11 : density === 'compact' ? 13 : 14),
                fontWeight: 600,
                lineHeight: 1,
                color: accentColor,
              }}
            >
              {monogram}
            </span>
          )}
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
