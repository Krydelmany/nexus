import { useEffect, useState } from 'react'

/**
 * Relógio com tick alinhado ao próximo múltiplo do intervalo (default 1 min).
 *
 * Deve viver num componente ISOLADO (a régua): só ele re-renderiza a cada minuto
 * — re-renderizar o grid de widgets por causa do relógio custa caro no Pi.
 */
export function useClock(intervalMs = 60_000): Date {
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    let timer = 0

    const schedule = () => {
      setNow(new Date())
      const delay = intervalMs - (Date.now() % intervalMs)
      timer = window.setTimeout(schedule, delay)
    }

    timer = window.setTimeout(schedule, intervalMs - (Date.now() % intervalMs))
    return () => window.clearTimeout(timer)
  }, [intervalMs])

  return now
}
