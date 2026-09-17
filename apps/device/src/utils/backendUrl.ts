const BACKEND_PORT = 8000

/**
 * Resolve a URL do backend para o app do device.
 *
 * Sem `VITE_BACKEND_URL`, assume que o backend está na **mesma máquina que serve
 * o app** — `localhost` no Pi/desktop, ou o IP da LAN quando o app é aberto pelo
 * celular. É isso que permite rodar o device no celular (via QR no desktop) sem
 * precisar fixar o IP no build. Com `VITE_BACKEND_URL` definida, ela manda.
 */
export function resolveBackendUrl(configured: string | undefined, hostname: string | undefined): string {
  const explicit = (configured ?? '').trim()
  if (explicit) return explicit

  const host = (hostname ?? '').trim()
  if (!host) return `http://localhost:${BACKEND_PORT}`
  return `http://${host}:${BACKEND_PORT}`
}

export const BACKEND_URL = resolveBackendUrl(
  import.meta.env.VITE_BACKEND_URL,
  typeof window !== 'undefined' ? window.location.hostname : undefined,
)
