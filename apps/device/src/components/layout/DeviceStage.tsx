import { useEffect, useState, type ReactNode } from 'react'
import { GRID_GEOMETRY } from 'shared-types'

const { STAGE_WIDTH, STAGE_HEIGHT } = GRID_GEOMETRY

function computeScale(): number {
  return Math.min(window.innerWidth / STAGE_WIDTH, window.innerHeight / STAGE_HEIGHT)
}

/**
 * Palco fixo 800×480 — a geometria REAL do touchscreen do Pi, em qualquer ambiente.
 *
 * Em dev (janela arbitrária) o palco é centralizado e escalado para caber, como um
 * emulador; no Pi (viewport exatamente 800×480) a escala é 1 e ele preenche a tela.
 * Assim os px que o LLM assume ao gerar HTML (shared-types GRID_GEOMETRY) valem
 * pixel-perfect também em dev. Bônus: o transform vira containing block para
 * position:fixed dos descendentes (toast, modais) — tudo ancora no palco.
 */
export function DeviceStage({ children }: { children: ReactNode }) {
  const [scale, setScale] = useState(() => computeScale())

  useEffect(() => {
    const onResize = () => setScale(computeScale())
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: '#000',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          width: STAGE_WIDTH,
          height: STAGE_HEIGHT,
          flexShrink: 0,
          transform: `scale(${scale})`,
          transformOrigin: 'center center',
          overflow: 'hidden',
          background: 'var(--bg)',
          // Moldura de emulador só quando escalado (em dev); no Pi (scale 1) é invisível
          boxShadow: scale === 1 ? 'none' : '0 0 0 1px rgba(255,255,255,0.07), 0 24px 80px rgba(0,0,0,0.6)',
        }}
      >
        {children}
      </div>
    </div>
  )
}
