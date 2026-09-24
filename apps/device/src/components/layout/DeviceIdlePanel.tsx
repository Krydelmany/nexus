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
 * para VITE_DESKTOP_URLS/VITE_DESKTOP_URL — sem elas, o QR não aparece.
 */

const parseUrlList = (...sources: (string | undefined)[]): string[] => {
  for (const source of sources) {
    const urls = (source ?? '')
      .split(',')
      .map(url => url.trim())
      .filter(Boolean)
    if (urls.length > 0) return urls
  }
  return []
}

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
  const desktopUrls = parseUrlList(
    import.meta.env.VITE_DESKTOP_URLS,
    import.meta.env.VITE_DESKTOP_URL,
  )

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
        {desktopUrls.length > 0 ? (
          <div className="flex flex-col items-center" style={{ gap: 10 }}>
            <span style={{ fontFamily: 'var(--font-sans)', fontSize: 13, fontWeight: 600, color: 'var(--text-primary)' }}>
              Abra o Desktop
            </span>
            <div className="flex items-center" style={{ gap: 12 }}>
              {desktopUrls.map(url => (
                <div
                  key={url}
                  className="flex items-center"
                  style={{
                    gap: 10,
                    padding: '10px 14px',
                    borderRadius: 18,
                    background: 'var(--surface-1)',
                    border: '1px solid var(--border)',
                    textAlign: 'left',
                  }}
                >
                  <div style={{ background: '#ffffff', borderRadius: 12, padding: 8, lineHeight: 0 }}>
                    <QRCodeSVG value={url} size={96} bgColor="#ffffff" fgColor="#0c0c0e" level="M" />
                  </div>
                  <code
                    style={{
                      fontFamily: 'var(--font-mono)',
                      fontSize: 11,
                      color: 'var(--text-tertiary)',
                      maxWidth: 150,
                      wordBreak: 'break-all',
                    }}
                  >
                    {url}
                  </code>
                </div>
              ))}
            </div>
            <span style={{ fontFamily: 'var(--font-sans)', fontSize: 11, lineHeight: 1.4, color: 'var(--text-tertiary)' }}>
              Escaneie o QR para montar este painel
            </span>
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
