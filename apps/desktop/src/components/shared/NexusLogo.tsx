import { useId } from 'react'
import { NEXUS_LOGO_CORE, NEXUS_LOGO_POLAR, NEXUS_LOGO_POLAR_LIGHT, NEXUS_LOGO_RIBBONS, NEXUS_LOGO_VIEWBOX } from 'shared-types'
import { useTheme } from '../../contexts/ThemeContext'

interface NexusLogoProps {
  size?: number
  color?: string
  thinking?: boolean
  label?: string
}

export function NexusLogo({ size = 28, color, thinking = false, label }: NexusLogoProps) {
  const { T, themeKey } = useTheme()
  const gradientPrefix = useId().replace(/[^a-zA-Z0-9]/g, '')
  // A marca é sempre azul (também nos temas Mono, que só tiram a cor da
  // interface). Fundos claros usam a Polar mais funda: as fitas "gelo" somem no
  // branco. Só um `color` explícito (ex.: barras de status) deixa a marca chapada.
  const polar = color === undefined
  const palette = themeKey.startsWith('light') ? NEXUS_LOGO_POLAR_LIGHT : NEXUS_LOGO_POLAR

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
      {polar && (
        <defs>
          {palette.ribbons.map((ribbon, index) => (
            <linearGradient
              key={index}
              id={`${gradientPrefix}-ribbon-${index}`}
              gradientUnits="userSpaceOnUse"
              x1={ribbon.x1}
              y1={ribbon.y1}
              x2={ribbon.x2}
              y2={ribbon.y2}
            >
              <stop stopColor={ribbon.from} />
              <stop offset="1" stopColor={ribbon.to} />
            </linearGradient>
          ))}
          <radialGradient id={`${gradientPrefix}-core`} cx=".4" cy=".37" r=".73">
            <stop stopColor={palette.core[0]} />
            <stop offset=".55" stopColor={palette.core[1]} />
            <stop offset="1" stopColor={palette.coreEdge} />
          </radialGradient>
        </defs>
      )}
      <g className={thinking ? 'nexus-logo__ribbons nexus-logo__ribbons--orbit' : 'nexus-logo__ribbons'}>
        {NEXUS_LOGO_RIBBONS.map((path, index) => (
          <path key={index} d={path} fill={polar ? `url(#${gradientPrefix}-ribbon-${index})` : undefined} />
        ))}
      </g>
      <g className="nexus-logo__core">
        <rect {...NEXUS_LOGO_CORE} fill={polar ? `url(#${gradientPrefix}-core)` : undefined} />
      </g>
    </svg>
  )
}
