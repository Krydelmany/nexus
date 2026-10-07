import { useEffect, useRef, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { resolveDeviceMobileUrls, isTailscaleUrl } from './deviceMobileUrl'

/**
 * "Abrir no celular" — QR que abre a tela do device (800×480) no celular, na
 * mesma rede. Fica na toolbar do estúdio (aba Layout), onde se configura o device.
 *
 * `VITE_DEVICE_URLS`/`VITE_DEVICE_URL` aceitam uma lista separada por vírgula: o
 * modo pair injeta todos os IPs da LAN (hotspot, cabo, Wi-Fi) e o celular escaneia
 * o que alcança. Sem eles, deriva do host que serve o desktop; em `localhost` o
 * painel explica como liberar.
 */
export function DeviceMobileQrButton() {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)

  // URLs lidas no render para poderem ser stubadas em teste.
  const deviceUrls = resolveDeviceMobileUrls(
    import.meta.env.VITE_DEVICE_URLS || import.meta.env.VITE_DEVICE_URL,
    typeof window !== 'undefined' ? window.location.hostname : undefined,
  )

  useEffect(() => {
    if (!open) return
    const onPointerDown = (event: PointerEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false)
        return
      }
      if (event.key !== 'Tab') return
      const focusable = panelRef.current?.querySelectorAll<HTMLElement>('a[href], button:not(:disabled)')
      if (!focusable?.length) {
        event.preventDefault()
        panelRef.current?.focus()
        return
      }
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    const frame = requestAnimationFrame(() => panelRef.current?.focus())
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
      triggerRef.current?.focus()
    }
  }, [open])

  return (
    <div className="device-qr" ref={containerRef}>
      <button
        ref={triggerRef}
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
          ref={panelRef}
          className="device-qr__panel"
          id="device-qr-panel"
          role="dialog"
          aria-label="Abrir o device no celular"
          tabIndex={-1}
        >
          {deviceUrls.length > 0 ? (
            <>
              <div className="device-qr__list">
                {deviceUrls.map(url => (
                  <div className="device-qr__entry" key={url}>
                    <div className="device-qr__code">
                      <QRCodeSVG value={url} size={120} bgColor="#ffffff" fgColor="#000000" level="M" />
                    </div>
                    <div className="device-qr__info">
                      <strong>Escaneie com o celular</strong>
                      {isTailscaleUrl(url) && <span>Tailscale — app ligado no celular</span>}
                      <code>{url}</code>
                    </div>
                  </div>
                ))}
              </div>
              <div className="device-qr__info">
                <span>
                  O celular precisa estar na mesma rede do PC que roda o device. Com mais de um
                  endereço, escaneie o da rede em que o celular está.
                </span>
              </div>
            </>
          ) : (
            <div className="device-qr__info">
              <strong>QR indisponível</strong>
              <span>
                Abra o desktop pelo IP da máquina (ex.: <code>http://192.168.0.10:5174</code>) ou
                defina <code>VITE_DEVICE_URLS</code> no desktop para gerar o QR.
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
