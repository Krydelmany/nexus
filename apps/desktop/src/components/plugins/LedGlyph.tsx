import type { LedTone } from './actionCandidatesModel'

/**
 * LED de 5 mm visto de frente, o mesmo desenho do widget no device: cúpula, base e
 * duas pernas. Aceso, ele brilha; sem o LED, fica apagado e translúcido.
 */
export function LedGlyph({ tone, size = 18, label }: { tone: LedTone | 'off'; size?: number; label?: string }) {
  return (
    <svg
      className="led-glyph"
      data-tone={tone}
      viewBox="0 0 40 60"
      width={size}
      height={size * 1.5}
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <path className="led-glyph__dome" d="M8 30V16a12 12 0 0 1 24 0v14z" />
      <ellipse className="led-glyph__shine" cx="15" cy="15" rx="3.5" ry="6" />
      <rect className="led-glyph__dome" x="5" y="30" width="30" height="5" rx="1.5" />
      <line className="led-glyph__leg" x1="15" y1="35" x2="15" y2="58" />
      <line className="led-glyph__leg" x1="25" y1="35" x2="25" y2="52" />
    </svg>
  )
}
