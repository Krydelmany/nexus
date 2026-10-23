import { resolveBackendUrl } from './backendUrl'

export const SERVER_URL = resolveBackendUrl(
  import.meta.env.VITE_BACKEND_URL,
  typeof window !== 'undefined' ? window.location.hostname : undefined,
)

// Token compartilhado com o backend (igual ao NEXUS_API_TOKEN). Vazio = sem auth.
export const NEXUS_TOKEN = (import.meta.env.VITE_NEXUS_TOKEN ?? '').trim()

// Injeta o header X-Nexus-Token em TODA chamada ao backend, sem precisar editar
// cada fetch espalhado pelo app. Só ativa quando há token (idempotente), então
// com auth desligada o comportamento é idêntico ao de antes.
if (NEXUS_TOKEN && typeof window !== 'undefined') {
  const w = window as unknown as { __nexusFetchPatched?: boolean }
  if (!w.__nexusFetchPatched) {
    w.__nexusFetchPatched = true
    const orig = window.fetch.bind(window)
    window.fetch = ((input: RequestInfo | URL, init?: RequestInit) => {
      try {
        const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
        if (url && url.startsWith(SERVER_URL)) {
          const headers = new Headers(init?.headers)
          headers.set('X-Nexus-Token', NEXUS_TOKEN)
          return orig(input, { ...init, headers })
        }
      } catch { /* fall through para o fetch original */ }
      return orig(input, init)
    }) as typeof window.fetch
  }
}
