const BACKEND_PORT = 8000

/**
 * Sem `VITE_BACKEND_URL`, o backend é a máquina que serve o app: `localhost` no
 * PC, ou o IP do Pi quando o desktop é aberto por `http://<ip-do-pi>:5174`.
 */
export function resolveBackendUrl(configured: string | undefined, hostname: string | undefined): string {
  const explicit = (configured ?? '').trim()
  if (explicit) return explicit

  const host = (hostname ?? '').trim()
  if (!host) return `http://localhost:${BACKEND_PORT}`
  return `http://${host}:${BACKEND_PORT}`
}
