import { useEffect, useState } from 'react'
import type { ActivityView } from '../../utils/activityController'
import './aura.css'

/**
 * Fica abaixo da média de ~22 quadros por segundo durante a aura? Então o aparelho
 * (o Pi) não aguenta a animação e ela passa a ficar estática pelo resto da sessão.
 * Mede ~90 quadros só enquanto a aura está acesa; fora disso não custa nada.
 */
const SAMPLE_FRAMES = 90
const SLOW_FRAME_MS = 45

function useFrameBudget(active: boolean): boolean {
  const [slow, setSlow] = useState(false)

  useEffect(() => {
    if (!active || slow || typeof requestAnimationFrame !== 'function') return
    let frame = 0
    let last = 0
    let total = 0
    let count = 0
    const tick = (time: number) => {
      if (last) {
        total += time - last
        count += 1
      }
      last = time
      if (count >= SAMPLE_FRAMES) {
        if (total / count > SLOW_FRAME_MS) setSlow(true)
        return
      }
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [active, slow])

  return slow
}

/**
 * Aura do device: uma luz suave que corre pelas bordas da tela inteira enquanto o
 * Nexus trabalha (assistente pensando, skin sendo aplicada) e se despede ao
 * terminar. O centro fica limpo, onde estão os widgets.
 *
 * Só usa `transform` e `opacity` numa camada única, sem blur nem backdrop-filter,
 * para não pesar no Raspberry Pi. Com "reduzir movimento" (ou num aparelho lento) a
 * luz fica parada.
 */
export function ActivityAura({ view }: { view: ActivityView }) {
  const slow = useFrameBudget(view.phase === 'working')
  return (
    <div
      className="aura"
      data-phase={view.phase}
      data-kind={view.kind ?? undefined}
      data-eco={slow || undefined}
      aria-hidden="true"
    >
      <div className="aura__spin" />
    </div>
  )
}
