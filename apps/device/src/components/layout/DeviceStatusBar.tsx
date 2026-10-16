import { GRID_GEOMETRY } from 'shared-types'
import { NexusLogo } from '../shared/NexusLogo'
import { useClock } from '../../hooks/useClock'
import { formatClock, formatShortDate } from '../../utils/clock'
import { CONNECTION_COLOR, CONNECTION_LABEL } from '../../utils/connectionState'
import type { ActiveProfile, ConnectionState } from '../../hooks/useDeviceController'
import './topbar.css'

/**
 * Barra superior (30px) do device — o único chrome persistente da tela.
 *
 * Sem fundo nem linha: ela se apoia no próprio fundo da tela, como a barra de
 * status de um celular. À esquerda, de quem é o painel (marca + perfil); à
 * direita, quando (data curta + relógio).
 *
 * A marca do Nexus é o estado: conectado é o normal e não tem rótulo (o texto fica
 * para leitores de tela); só "Reconectando"/"Offline" aparecem. Enquanto o Nexus
 * trabalha, as fitas da marca giram (mesmo gesto do desktop).
 *
 * Telemetria de layout (`4w · 4×4`) só com `?debug` na URL.
 */

// Fallback para payloads legados sem first_name: "Maria, 75 anos" → "Maria".
function profileFirstName(name: string): string {
  return name.split(',')[0].trim() || name
}

export function DeviceStatusBar({
  connection,
  profile,
  widgetCount,
  columns,
  rows,
  now,
  debug,
  busy = false,
}: {
  connection: ConnectionState
  profile?: ActiveProfile
  widgetCount: number
  columns: number
  rows: number
  // Injeção do relógio só para testes determinísticos (renderToStaticMarkup).
  now?: Date
  // Telemetria de layout: default lê ?debug da URL; testes injetam direto.
  debug?: boolean
  // O Nexus está trabalhando (assistente pensando, skin sendo aplicada): a marca gira.
  busy?: boolean
}) {
  const live = useClock()
  const time = now ?? live
  const connected = connection === 'connected'
  const showDebug = debug ?? (
    typeof window !== 'undefined'
    && new URLSearchParams(window.location.search).has('debug')
  )
  const firstName = profile ? (profile.first_name || profileFirstName(profile.name)) : null

  return (
    <div className="device-topbar" data-connection={connection} style={{ height: GRID_GEOMETRY.STATUS_BAR_HEIGHT }}>
      <span className="device-topbar__brand">
        <span
          className={connection === 'reconnecting' ? 'device-topbar__mark indicator-breathe' : 'device-topbar__mark'}
          style={{ color: connected ? 'var(--text-secondary)' : CONNECTION_COLOR[connection] }}
        >
          <NexusLogo size={13} color="currentColor" thinking={busy} />
        </span>
        {connected ? (
          <span className="device-topbar__sr">Nexus Core conectado</span>
        ) : (
          <span className="device-topbar__state" style={{ color: CONNECTION_COLOR[connection] }}>
            {CONNECTION_LABEL[connection]}
          </span>
        )}

        {/* Perfil ativo — de quem é este painel (o backend emite user_profile_changed) */}
        {profile && firstName && (
          <span className="device-topbar__profile" key={profile.name} title={profile.name}>
            <span className="device-topbar__name">{firstName}</span>
          </span>
        )}
      </span>

      <span className="device-topbar__spacer" />

      {showDebug && (
        <span className="device-topbar__debug">{widgetCount}w · {columns}×{rows}</span>
      )}

      <span className="device-topbar__date">{formatShortDate(time)}</span>
      <span className="device-topbar__clock">{formatClock(time)}</span>
    </div>
  )
}
