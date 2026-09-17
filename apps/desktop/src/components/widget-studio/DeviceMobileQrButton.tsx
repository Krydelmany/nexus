import { useEffect, useRef, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { resolveDeviceMobileUrl } from './deviceMobileUrl'

/**
 * "Abrir no celular" — QR que abre a tela do device (800×480) no celular, na
 * mesma rede. Fica na toolbar do estúdio (aba Layout), onde se configura o device.
 *
 * Em `localhost` não dá para gerar uma URL que o celular alcance; nesse caso o
 * painel explica como liberar (abrir o desktop pelo IP ou definir VITE_DEVICE_URL).
 */
export function DeviceMobileQrButton() {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  // URL lida no render para poder ser stubada em teste.
  const deviceUrl = resolveDeviceMobileUrl(
    import.meta.env.VITE_DEVICE_URL,
    typeof window !== 'undefined' ? window.location.hostname : undefined,
  )

  useEffect(() => {
    if (!open) return
    const onPointerDown = (event: PointerEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  return (
    <div className="device-qr" ref={containerRef}>
      <button
        type="button"
        className="studio-button studio-button--quiet"
        aria-expanded={open}
        aria-controls="device-qr-panel"
        onClick={() => setOpen(current => !current)}
      >
        <svg
          width="15"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <rect x="6" y="2.5" width="12" height="19" rx="2.4" />
          <line x1="10.5" y1="18.5" x2="13.5" y2="18.5" />
        </svg>
        Abrir no celular
      </button>

      {open && (
        <div
          className="device-qr__panel"
          id="device-qr-panel"
          role="dialog"
          aria-label="Abrir o device no celular"
        >
          {deviceUrl ? (
            <>
              <div className="device-qr__code">
                <QRCodeSVG value={deviceUrl} size={144} bgColor="#ffffff" fgColor="#000000" level="M" />
              </div>
              <div className="device-qr__info">
                <strong>Escaneie com o celular</strong>
                <span>O celular precisa estar na mesma rede do PC que roda o device.</span>
                <code>{deviceUrl}</code>
              </div>
            </>
          ) : (
            <div className="device-qr__info">
              <strong>QR indisponível</strong>
              <span>
                Abra o desktop pelo IP da máquina (ex.: <code>http://192.168.0.10:5174</code>) ou
                defina <code>VITE_DEVICE_URL</code> no desktop para gerar o QR.
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
