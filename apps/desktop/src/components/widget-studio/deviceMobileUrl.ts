const DEVICE_PORT = 5173

/**
 * URL do app do device para abrir no celular.
 *
 * - `VITE_DEVICE_URL` manda quando definida (use o IP/URL alcançável pela LAN);
 * - senão, deriva do host que está servindo o desktop (mesmo IP, porta do device);
 * - em `localhost` não existe URL alcançável pelo celular → `null`.
 */
export function resolveDeviceMobileUrl(
  configuredUrl: string | undefined,
  hostname: string | undefined,
): string | null {
  const configured = (configuredUrl ?? '').trim()
  if (configured) return configured

  const host = (hostname ?? '').trim()
  if (!host || host === 'localhost' || host === '127.0.0.1' || host === '::1' || host === '[::1]') {
    return null
  }
  return `http://${host}:${DEVICE_PORT}`
}
