import { NEXUS_LOGO_WORDMARK, NEXUS_LOGO_WORDMARK_VIEWBOX } from 'shared-types'
import { useTheme } from '../../contexts/ThemeContext'

interface NexusWordmarkProps {
  height?: number
  color?: string
  label?: string
}

/** Aspect ratio of the kit's NEXUS lettering (514 x 84). */
const WORDMARK_ASPECT = 514 / 84

/**
 * The NEXUS text logo is always monochrome (currentColor — white on dark
 * themes, black on light ones), in every theme including the default Escuro.
 * Only the graphic mark (NexusLogo) carries the Polar palette.
 */
export function NexusWordmark({ height = 16, color, label = 'Nexus' }: NexusWordmarkProps) {
  const { T } = useTheme()

  return (
    <svg
      width={height * WORDMARK_ASPECT}
      height={height}
      viewBox={NEXUS_LOGO_WORDMARK_VIEWBOX}
      fill="currentColor"
      role="img"
      aria-label={label}
      focusable="false"
      style={{ display: 'block', flexShrink: 0, color: color ?? T.t1 }}
    >
      <path d={NEXUS_LOGO_WORDMARK} />
    </svg>
  )
}
