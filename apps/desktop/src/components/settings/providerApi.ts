import { SERVER_URL } from '../../config'

/** Emitido quando o provider ativo muda — o seletor de modelo escuta e recarrega. */
export const PROVIDER_CHANGED_EVENT = 'nexus:provider-changed'
export const PROVIDER_REQUEST_TIMEOUT_MS = 8_000

export type LlmProvider = {
  id: string
  label: string
  available: boolean
  defaultModel: string
}
export type ProviderSettings = {
  current: string
  currentLabel: string
  currentModel: string
  currentModelLabel: string
  providers: LlmProvider[]
}
export type ProviderConfirmation = { id: string; label: string; currentModel: string }

function isProvider(value: unknown): value is LlmProvider {
  if (!value || typeof value !== 'object') return false
  const provider = value as Record<string, unknown>
  return typeof provider.id === 'string' && provider.id.trim().length > 0
    && typeof provider.label === 'string' && provider.label.trim().length > 0
    && typeof provider.available === 'boolean'
}

function abortError(): Error {
  return new DOMException('Requisição cancelada.', 'AbortError')
}

async function requestJson(
  input: string,
  init: RequestInit,
  signal: AbortSignal | undefined,
  timeoutMessage: string,
): Promise<unknown> {
  if (signal?.aborted) throw abortError()
  const controller = new AbortController()
  const forwardAbort = () => controller.abort(signal?.reason instanceof Error ? signal.reason : abortError())
  signal?.addEventListener('abort', forwardAbort, { once: true })
  const timeoutId = setTimeout(() => controller.abort(new Error(timeoutMessage)), PROVIDER_REQUEST_TIMEOUT_MS)
  try {
    const response = await fetch(input, { ...init, signal: controller.signal })
    if (!response.ok) throw new Error(`O Nexus Core respondeu com status ${response.status}.`)
    try {
      return await response.json()
    } catch {
      throw new Error('O Nexus Core retornou uma resposta inválida.')
    }
  } finally {
    clearTimeout(timeoutId)
    signal?.removeEventListener('abort', forwardAbort)
  }
}

export async function loadProviders(signal?: AbortSignal): Promise<ProviderSettings> {
  const data = await requestJson(
    `${SERVER_URL}/api/provider`, {}, signal,
    'O carregamento dos providers excedeu o tempo limite.',
  )
  if (!data || typeof data !== 'object') throw new Error('Catálogo de providers inválido.')
  const payload = data as Record<string, unknown>
  if (
    typeof payload.current !== 'string' || !payload.current.trim()
    || typeof payload.current_label !== 'string' || !payload.current_label.trim()
    || !Array.isArray(payload.providers)
    || payload.providers.length === 0
    || !payload.providers.every(isProvider)
  ) {
    throw new Error('Catálogo de providers inválido.')
  }
  return {
    current: payload.current,
    currentLabel: payload.current_label,
    currentModel: typeof payload.current_model === 'string' ? payload.current_model : '',
    currentModelLabel: typeof payload.current_model_label === 'string' ? payload.current_model_label : '',
    providers: (payload.providers as Array<Record<string, unknown>>).map(provider => ({
      id: provider.id as string,
      label: provider.label as string,
      available: provider.available as boolean,
      defaultModel: typeof provider.default_model === 'string' ? provider.default_model : '',
    })),
  }
}

export async function changeProvider(id: string, signal?: AbortSignal): Promise<ProviderConfirmation> {
  const data = await requestJson(`${SERVER_URL}/api/provider`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ provider_id: id }),
  }, signal, 'A troca de provider excedeu o tempo limite.')
  if (!data || typeof data !== 'object') throw new Error('Confirmação de provider inválida.')
  const payload = data as Record<string, unknown>
  if (payload.status !== 'ok' || typeof payload.provider !== 'string' || typeof payload.provider_label !== 'string') {
    throw new Error(
      typeof payload.message === 'string' ? payload.message : 'Confirmação de provider inválida.',
    )
  }
  const confirmation: ProviderConfirmation = {
    id: payload.provider,
    label: payload.provider_label,
    currentModel: typeof payload.current_model === 'string' ? payload.current_model : '',
  }
  if (typeof window !== 'undefined' && typeof CustomEvent !== 'undefined') {
    window.dispatchEvent(new CustomEvent(PROVIDER_CHANGED_EVENT, { detail: confirmation }))
  }
  return confirmation
}
