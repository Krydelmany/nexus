import { NEXUS_LOGO_CORE, NEXUS_LOGO_RIBBONS, NEXUS_LOGO_VIEWBOX } from 'shared-types'
import { useTheme } from '../../contexts/ThemeContext'

interface NexusLogoProps {
  size?: number
  color?: string
  thinking?: boolean
  label?: string
}

export function NexusLogo({ size = 28, color, thinking = false, label }: NexusLogoProps) {
  const { T } = useTheme()

  return (
    <svg
      width={size}
      height={size}
      viewBox={NEXUS_LOGO_VIEWBOX}
      fill="currentColor"
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
      style={{ display: 'block', flexShrink: 0, color: color ?? T.t1 }}
    >
      <g className={thinking ? 'nexus-logo__ribbons nexus-logo__ribbons--orbit' : 'nexus-logo__ribbons'}>
        {NEXUS_LOGO_RIBBONS.map((path, index) => <path key={index} d={path} />)}
      </g>
      <g className="nexus-logo__core">
        <rect {...NEXUS_LOGO_CORE} />
      </g>
    </svg>
  )
}
