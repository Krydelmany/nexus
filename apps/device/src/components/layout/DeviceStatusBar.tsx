import { GRID_GEOMETRY } from 'shared-types'
import { useClock } from '../../hooks/useClock'
import { formatClock } from '../../utils/clock'
import { CONNECTION_COLOR, CONNECTION_LABEL } from '../../utils/connectionState'
import type { ActiveProfile, ConnectionState } from '../../hooks/useDeviceController'

/**
 * Régua inferior (30px) do device — o único chrome persistente da tela.
 *
 * Antes era um rodapé de debug ("Nw · C×R") com cores hardcoded; agora é a
 * telemetria do instrumento: conexão, perfil ativo, contagem de widgets e relógio.
 * O relógio vive no próprio componente (useClock) para não re-renderizar o grid.
 */

// "Maria, 75 anos" → "Maria": na régua cabe o nome, não o descritor do perfil.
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
}: {
  connection: ConnectionState
  profile?: ActiveProfile
  widgetCount: number
  columns: number
  rows: number
  // Injeção do relógio só para testes determinísticos (renderToStaticMarkup).
  now?: Date
}) {
  const live = useClock()
  const clock = formatClock(now ?? live)
  const dotColor = CONNECTION_COLOR[connection]

  return (
    <div
      className="flex items-center shrink-0"
      style={{
        height: GRID_GEOMETRY.STATUS_BAR_HEIGHT,
        padding: '0 16px',
        gap: 10,
        borderTop: '1px solid var(--border)',
        background: 'var(--surface-1)',
        fontFamily: 'var(--font-mono)',
        overflow: 'hidden',
      }}
    >
      {/* Conexão — ponto estável (a cor sozinha comunica o estado, seguindo a
          identidade monocromática do device); reconectando fica âmbar */}
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
        <span
          style={{
            display: 'inline-block',
            width: 6,
            height: 6,
            borderRadius: '50%',
            background: dotColor,
            flexShrink: 0,
          }}
        />
        <span
          style={{
            fontSize: 10,
            letterSpacing: '0.06em',
            whiteSpace: 'nowrap',
            color: connection === 'offline' ? 'var(--text-disabled)' : 'var(--text-secondary)',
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
              }}
            >
              {profileFirstName(profile.name)}
            </span>
          </span>
        </>
      )}

      <span style={{ flex: 1, minWidth: 0 }} />

      {/* Telemetria de layout — debug, em tom dim */}
      <span
        style={{
          fontSize: 10,
          letterSpacing: '0.04em',
          color: 'var(--text-disabled)',
          whiteSpace: 'nowrap',
        }}
      >
        {widgetCount}w · {columns}×{rows}
      </span>

      <Divider />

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
