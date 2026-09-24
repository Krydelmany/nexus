import { GRID_GEOMETRY } from 'shared-types'
import { NexusLogo } from '../shared/NexusLogo'
import { useClock } from '../../hooks/useClock'
import { formatClock } from '../../utils/clock'
import { CONNECTION_COLOR, CONNECTION_LABEL } from '../../utils/connectionState'
import type { ActiveProfile, ConnectionState } from '../../hooks/useDeviceController'

/**
 * Régua SUPERIOR (30px) do device — o único chrome persistente da tela.
 *
 * No topo porque lê como barra de status: enquadra o conteúdo e libera a borda
 * inferior, que é onde o dedo toca. O estado de conexão é a PRÓPRIA MARCA do
 * Nexus em tom monocromático — o ponto verde destoava da identidade do painel;
 * reconectar é a única exceção semântica (âmbar, respirando).
 *
 * Telemetria de layout (`4w · 4×4`) saiu da vista: é ruído de desenvolvedor.
 * Com `?debug` na URL ela volta, discreta, para inspeção no Pi.
 *
 * O relógio vive no próprio componente (useClock) para não re-renderizar o grid.
 */

// Fallback para payloads legados sem first_name: "Maria, 75 anos" → "Maria".
function profileFirstName(name: string): string {
  return name.split(',')[0].trim() || name
}

function Divider() {
  return <span style={{ width: 1, height: 12, background: 'var(--border)', flexShrink: 0 }} />
}

export function DeviceStatusBar({
  connection,
  profile,
  widgetCount,
  columns,
  rows,
  now,
  debug,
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
}) {
  const live = useClock()
  const clock = formatClock(now ?? live)
  const stateColor = CONNECTION_COLOR[connection]
  const reconnecting = connection === 'reconnecting'
  const showDebug = debug ?? (
    typeof window !== 'undefined'
    && new URLSearchParams(window.location.search).has('debug')
  )

  return (
    <div
      className="flex items-center shrink-0"
      style={{
        height: GRID_GEOMETRY.STATUS_BAR_HEIGHT,
        padding: '0 14px',
        gap: 10,
        borderBottom: '1px solid var(--border)',
        background: 'var(--surface-1)',
        fontFamily: 'var(--font-mono)',
        overflow: 'hidden',
      }}
    >
      {/* Marca = estado da conexão (monocromático; âmbar só reconectando) */}
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7, minWidth: 0 }}>
        <span
          className={reconnecting ? 'indicator-breathe' : undefined}
          style={{
            display: 'flex',
            color: stateColor,
            opacity: connection === 'offline' ? 0.55 : 1,
          }}
        >
          <NexusLogo size={12} color="currentColor" />
        </span>
        <span
          style={{
            fontSize: 10,
            letterSpacing: '0.06em',
            whiteSpace: 'nowrap',
            color: connection === 'connected' ? 'var(--text-tertiary)' : stateColor,
          }}
        >
          {CONNECTION_LABEL[connection]}
        </span>
      </span>

      {/* Perfil ativo — de quem é este painel (o backend emite user_profile_changed) */}
      {profile && (
        <>
          <Divider />
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
            <span style={{ fontSize: 9, letterSpacing: '0.14em', color: 'var(--text-disabled)' }}>
              PERFIL
            </span>
            <span
              key={profile.name}
              title={profile.name}
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: 11,
                fontWeight: 500,
                color: 'var(--text-secondary)',
                maxWidth: 130,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
                // key={profile.name} reanima a troca de perfil (novo nome entra)
                animation: 'profileSwap var(--motion-base, 240ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)) both',
              }}
            >
              {profile.first_name || profileFirstName(profile.name)}
            </span>
          </span>
        </>
      )}

      <span style={{ flex: 1, minWidth: 0 }} />

      {/* Telemetria de layout — só com ?debug (ruído na vista normal) */}
      {showDebug && (
        <>
          <span
            style={{
              fontSize: 9.5,
              letterSpacing: '0.04em',
              color: 'var(--text-disabled)',
              whiteSpace: 'nowrap',
            }}
          >
            {widgetCount}w · {columns}×{rows}
          </span>
          <Divider />
        </>
      )}

      <span
        style={{
          fontSize: 13,
          fontWeight: 500,
          color: 'var(--text-primary)',
          fontVariantNumeric: 'tabular-nums',
          letterSpacing: '0.02em',
          whiteSpace: 'nowrap',
        }}
      >
        {clock}
      </span>
    </div>
  )
}
