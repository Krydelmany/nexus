import { QRCodeSVG } from 'qrcode.react'
import { NexusLogo } from '../shared/NexusLogo'
import { useClock } from '../../hooks/useClock'
import { formatClock, formatFullDate } from '../../utils/clock'
import { CONNECTION_COLOR, CONNECTION_IDLE_TEXT } from '../../utils/connectionState'
import type { ConnectionState } from '../../hooks/useDeviceController'

/**
 * Painel de espera — o que a tela mostra quando não há nenhum widget ativo.
 *
 * Antes era logo + "Nenhum widget ativo" + botão que abria localhost:5174
 * (hardcoded e inútil no Pi). Agora o relógio é o hero (a tela ociosa tem
 * propósito: é o relógio do ambiente) e o acesso ao Desktop vira QR apontando
 * para VITE_DESKTOP_URL — sem a variável, o QR simplesmente não aparece.
 */

export function DeviceIdlePanel({
  connection,
  now,
}: {
  connection: ConnectionState
  // Injeção do relógio só para testes determinísticos (renderToStaticMarkup).
  now?: Date
}) {
  const live = useClock()
  const clock = now ?? live

  // Lido no render (não no import) para poder ser stubado em teste.
  const desktopUrl = (import.meta.env.VITE_DESKTOP_URL ?? '').trim()

  return (
    <div className="flex items-center justify-center h-full text-center">
      <div
        className="flex flex-col items-center"
        style={{
          gap: 22,
          // Entra depois dos widgets antigos saírem (DeviceScreen mantém o exit
          // em stagger antes de montar o empty state) — sem corte seco.
          animation: 'idleIn var(--motion-slow, 400ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)) both',
        }}
      >
        {/* Relógio — hero da tela ociosa */}
        <div className="flex flex-col items-center" style={{ gap: 2 }}>
          <span
            style={{
              fontFamily: 'var(--font-mono)',
              fontWeight: 600,
              fontSize: 68,
              lineHeight: 1,
              letterSpacing: '-0.01em',
              fontVariantNumeric: 'tabular-nums',
              color: 'var(--text-primary)',
            }}
          >
            {formatClock(clock)}
          </span>
          <span style={{ fontFamily: 'var(--font-sans)', fontSize: 13, color: 'var(--text-tertiary)' }}>
            {formatFullDate(clock)}
          </span>
        </div>

        {/* Acesso ao Desktop */}
        {desktopUrl ? (
          <div
            className="flex items-center"
            style={{
              gap: 14,
              padding: '12px 16px',
              borderRadius: 18,
              background: 'var(--surface-1)',
              border: '1px solid var(--border)',
              textAlign: 'left',
            }}
          >
            <div style={{ background: '#ffffff', borderRadius: 12, padding: 8, lineHeight: 0 }}>
              <QRCodeSVG value={desktopUrl} size={96} bgColor="#ffffff" fgColor="#0c0c0e" level="M" />
            </div>
            <div className="flex flex-col" style={{ gap: 3, maxWidth: 170 }}>
              <span style={{ fontFamily: 'var(--font-sans)', fontSize: 13, fontWeight: 600, color: 'var(--text-primary)' }}>
                Abra o Desktop
              </span>
              <span style={{ fontFamily: 'var(--font-sans)', fontSize: 11, lineHeight: 1.4, color: 'var(--text-tertiary)' }}>
                Escaneie o QR para montar este painel
              </span>
            </div>
          </div>
        ) : (
          <p style={{ fontFamily: 'var(--font-sans)', fontSize: 13, color: 'var(--text-tertiary)', margin: 0 }}>
            Peça um widget pelo chat no Desktop
          </p>
        )}

        {/* Marca + estado da conexão */}
        <div className="flex items-center" style={{ gap: 10 }}>
          <NexusLogo size={28} />
          <span className="flex items-center" style={{ gap: 6 }}>
            <span
              className={connection === 'reconnecting' ? 'indicator-breathe' : undefined}
              style={{
                display: 'inline-block',
                width: 6,
                height: 6,
                borderRadius: '50%',
                background: CONNECTION_COLOR[connection],
                flexShrink: 0,
              }}
            />
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: 10,
                letterSpacing: '0.06em',
                color: 'var(--text-disabled)',
                whiteSpace: 'nowrap',
              }}
            >
              {CONNECTION_IDLE_TEXT[connection]}
            </span>
          </span>
        </div>
      </div>
    </div>
  )
}
