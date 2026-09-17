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
}: {
  size?: number
  color?: string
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
      {NEXUS_LOGO_RIBBONS.map((path, index) => <path key={index} d={path} />)}
      <rect {...NEXUS_LOGO_CORE} />
    </svg>
  )
}
