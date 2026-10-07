import { useEffect, useState } from 'react'
import type { UserProfile } from '../../types/desktop'

export interface StudioStatusBarProps {
  connected: boolean
  widgetCount: number
  columns: number
  profile?: UserProfile | null
  /** Relógio injetado só para teste determinístico. */
  now?: Date
}

function firstNameOf(profile?: UserProfile | null) {
  return profile?.name?.split(' ')[0] ?? null
}

function useMinuteClock(now?: Date) {
  const [current, setCurrent] = useState(() => now ?? new Date())
  useEffect(() => {
    if (now) return
    const timer = window.setInterval(() => setCurrent(new Date()), 15_000)
    return () => window.clearInterval(timer)
  }, [now])
  return now ?? current
}

/**
 * Espelho honesto da régua de status do device (os mesmos 30px do topo).
 *
 * Mostra dados de verdade — nome do perfil, relógio e conexão — para o preview
 * do estúdio ser 1:1 com a tela do Pi, e não um enfeite.
 */
export function StudioStatusBar({ connected, widgetCount, columns, profile, now }: StudioStatusBarProps) {
  const clock = useMinuteClock(now)
  const firstName = firstNameOf(profile)
  const time = `${String(clock.getHours()).padStart(2, '0')}:${String(clock.getMinutes()).padStart(2, '0')}`

  return (
    <div className="studio-statusbar" aria-label="Status do device (prévia)">
      <span className="studio-statusbar__brand">NEXUS</span>
      {firstName && <span className="studio-statusbar__profile">{firstName}</span>}
      <span className="studio-statusbar__spacer" />
      <span className="studio-statusbar__meta" aria-hidden="true">{`${widgetCount} widget${widgetCount === 1 ? '' : 's'} · ${columns} colunas`}</span>
      <span className="studio-statusbar__time">{time}</span>
      <span className="studio-statusbar__connection" data-connected={connected} title={connected ? 'Device conectado' : 'Device offline'} />
    </div>
  )
}
