import { NEXUS_LOGO_CORE, NEXUS_LOGO_RIBBONS, NEXUS_LOGO_VIEWBOX } from 'shared-types'

/**
 * Marca oficial do Nexus (ribbons entrelaçadas + core) — geometria única em
 * `shared-types/branding`, a mesma usada no favicon e no desktop.
 *
 * `size` define o lado renderizado; `color` aceita qualquer cor CSS (default: o
 * token de texto primário do device, para acompanhar o perfil ativo).
 */
export function NexusLogo({
  size = 72,
  color = 'var(--text-primary)',
  thinking = false,
}: {
  size?: number
  color?: string
  /** As fitas giram devagar: o Nexus está trabalhando (mesmo gesto do desktop). */
  thinking?: boolean
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox={NEXUS_LOGO_VIEWBOX}
      fill="currentColor"
      role="img"
      aria-label="Nexus"
      focusable="false"
      style={{ display: 'block', color, flexShrink: 0 }}
    >
      <g className={thinking ? 'nexus-logo__ribbons nexus-logo__ribbons--orbit' : 'nexus-logo__ribbons'}>
        {NEXUS_LOGO_RIBBONS.map((path, index) => <path key={index} d={path} />)}
      </g>
      <rect {...NEXUS_LOGO_CORE} />
    </svg>
  )
}
