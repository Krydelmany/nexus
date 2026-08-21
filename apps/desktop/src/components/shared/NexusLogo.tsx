import { useTheme } from '../../contexts/ThemeContext'

interface NexusLogoProps {
  size?: number
  color?: string
  thinking?: boolean
}

const NODES = [0, 60, 120, 180, 240, 300]
const DELAYS = [0, 0.18, 0.36, 0.54, 0.36, 0.18]

export function NexusLogo({ size = 18, color, thinking = false }: NexusLogoProps) {
  const { T } = useTheme()
  const c = color ?? T.violet2

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      style={{ overflow: 'visible', flexShrink: 0 }}
    >
      {/* Center node */}
      <circle
        cx="12" cy="12" r="2.2"
        fill={c}
        style={{
          animation: thinking
            ? 'logoCenter 1.2s ease-in-out infinite'
            : 'logoCenterIdle 3s ease-in-out infinite',
        }}
      />
      {thinking && (
        <circle
          cx="12" cy="12" r="2.2"
          fill={c}
          style={{ animation: 'logoHalo 1.2s ease-in-out infinite', opacity: 0 }}
        />
      )}

      {/* Peripheral nodes */}
      {NODES.map((deg, i) => {
        const r = 8
        const a = (deg * Math.PI) / 180
        const x = 12 + r * Math.cos(a)
        const y = 12 + r * Math.sin(a)
        const baseR = i % 2 === 0 ? 1.4 : 1
        const baseOp = i % 2 === 0 ? 0.9 : 0.5
        return (
          <g key={i}>
            <line
              x1="12" y1="12" x2={x} y2={y}
              stroke={c}
              strokeWidth="0.8"
              style={{
                opacity: thinking ? undefined : 0.4,
                animation: thinking
                  ? `logoLine 1.2s ease-in-out ${DELAYS[i]}s infinite`
                  : undefined,
              }}
            />
            <circle
              cx={x} cy={y} r={baseR}
              fill={c}
              style={{
                fillOpacity: thinking ? undefined : baseOp,
                animation: thinking
                  ? `logoNode 1.2s ease-in-out ${DELAYS[i]}s infinite`
                  : `logoNodeIdle 3s ease-in-out ${i * 0.4}s infinite`,
              }}
            />
            {thinking && (
              <circle
                r="0.8"
                fill={c}
                // Enquanto aguarda o delay, a partícula não pode ficar na
                // coordenada padrão do SVG (0,0), fora da constelação.
                style={{ opacity: 0, animation: `logoParticle 1.2s ease-in-out ${DELAYS[i]}s infinite` }}
              >
                <animateMotion
                  dur="1.2s"
                  begin={`${DELAYS[i]}s`}
                  repeatCount="indefinite"
                  path={`M 12 12 L ${x} ${y}`}
                  calcMode="spline"
                  keySplines="0.4 0 0.6 1"
                />
              </circle>
            )}
          </g>
        )
      })}
    </svg>
  )
}
