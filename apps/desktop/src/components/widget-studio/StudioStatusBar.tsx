import { useEffect, useState } from 'react'
import type { UserProfile } from '../../types/desktop'
import { profileFirstName } from '../../utils/profileName'
import { NexusLogo } from '../shared/NexusLogo'
import { formatShortDate } from '../../utils/deviceClock'
import './studio-statusbar.css'

export interface StudioStatusBarProps {
  connected: boolean
  profile?: UserProfile | null
  /** Relógio injetado só para teste determinístico. */
  now?: Date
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
 * Espelho da barra superior do device (DeviceStatusBar, 30px): transparente sobre
 * o fundo da tela, marca + primeiro nome à esquerda, data curta + relógio à direita.
 * Conectado não tem rótulo; só "Offline" aparece, como no aparelho.
 */
export function StudioStatusBar({ connected, profile, now }: StudioStatusBarProps) {
  const clock = useMinuteClock(now)
  const firstName = profileFirstName(profile)
  const time = `${String(clock.getHours()).padStart(2, '0')}:${String(clock.getMinutes()).padStart(2, '0')}`

  return (
    <div className="studio-statusbar" data-connected={connected} aria-label="Barra superior do device (prévia)">
      <span className="studio-statusbar__brand">
        <span className="studio-statusbar__mark">
          <NexusLogo size={13} color="currentColor" />
        </span>
        {!connected && <span className="studio-statusbar__state">Offline</span>}
        {firstName && <span className="studio-statusbar__name">{firstName}</span>}
      </span>
      <span className="studio-statusbar__spacer" />
      <span className="studio-statusbar__date">{formatShortDate(clock)}</span>
      <span className="studio-statusbar__clock">{time}</span>
    </div>
  )
}
