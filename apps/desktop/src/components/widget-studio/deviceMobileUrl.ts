const DEVICE_PORT = 5173

/**
 * URLs do app do device para abrir no celular.
 *
 * - `VITE_DEVICE_URLS` (lista separada por vírgula) manda quando definida —
 *   o modo pair injeta todos os IPs da LAN para o celular escolher o alcançável;
 * - senão `VITE_DEVICE_URL` (configuração manual de um IP só);
 * - senão deriva do host que está servindo o desktop (mesmo IP, porta do device);
 * - em `localhost` não existe URL alcançável pelo celular → lista vazia.
 */
export function resolveDeviceMobileUrls(
  configuredUrls: string | undefined,
  hostname: string | undefined,
): string[] {
  const parsed = (configuredUrls ?? '')
    .split(',')
    .map(url => url.trim())
    .filter(Boolean)
  if (parsed.length > 0) return parsed

  const host = (hostname ?? '').trim()
  if (!host || host === 'localhost' || host === '127.0.0.1' || host === '::1' || host === '[::1]') {
    return []
  }
  return [`http://${host}:${DEVICE_PORT}`]
}

/**
 * True para endereços do Tailscale (faixa CGNAT 100.64.0.0/10). Esses QRs só
 * funcionam no celular com o app Tailscale ligado e logado no mesmo tailnet.
 */
export function isTailscaleUrl(url: string): boolean {
  try {
    const [a, b] = new URL(url).hostname.split('.').map(Number)
    return a === 100 && b >= 64 && b <= 127
  } catch {
    return false
  }
}
