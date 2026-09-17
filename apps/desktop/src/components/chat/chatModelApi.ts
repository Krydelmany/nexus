import { SERVER_URL } from '../../config'

export type ChatModel = { id: string; label: string }
export type ChatModelProvider = { id: string; label: string }
export type ChatModelCatalogue = {
  current: ChatModel
  models: ChatModel[]
  provider: ChatModelProvider | null
  fallbackProviderLabel: string | null
}
export const MODEL_CATALOGUE_TIMEOUT_MS = 8_000

function isChatModel(value: unknown): value is ChatModel {
  if (!value || typeof value !== 'object') return false
  const model = value as Record<string, unknown>
  return typeof model.id === 'string' && model.id.trim().length > 0
    && typeof model.label === 'string' && model.label.trim().length > 0
}

function readProvider(payload: Record<string, unknown>): ChatModelProvider | null {
  if (typeof payload.provider !== 'string' || !payload.provider.trim()) return null
  const label = typeof payload.provider_label === 'string' && payload.provider_label.trim()
    ? payload.provider_label
    : payload.provider
  return { id: payload.provider, label }
}

function readFallbackProviderLabel(payload: Record<string, unknown>): string | null {
  return typeof payload.fallback_provider_label === 'string' && payload.fallback_provider_label.trim()
    ? payload.fallback_provider_label
    : null
}

async function readJson(response: Response): Promise<unknown> {
  if (!response.ok) throw new Error(`O Nexus Core respondeu com status ${response.status}.`)
  try {
    return await response.json()
  } catch {
    throw new Error('O Nexus Core retornou uma resposta inválida.')
  }
}

function abortReason(signal?: AbortSignal): Error {
  return signal?.reason instanceof Error
    ? signal.reason
    : new DOMException('Requisição cancelada.', 'AbortError')
}

async function requestJson(
  input: string,
  init: RequestInit,
  signal: AbortSignal | undefined,
  timeoutMessage: string,
): Promise<unknown> {
  if (signal?.aborted) throw abortReason(signal)

  const requestController = new AbortController()
  const forwardAbort = () => requestController.abort(abortReason(signal))
  signal?.addEventListener('abort', forwardAbort, { once: true })

  const timeoutError = new Error(timeoutMessage)
  const timeoutId = setTimeout(
    () => requestController.abort(timeoutError),
    MODEL_CATALOGUE_TIMEOUT_MS,
  )
  const aborted = new Promise<never>((_, reject) => {
    requestController.signal.addEventListener('abort', () => {
      reject(abortReason(requestController.signal))
    }, { once: true })
  })

  try {
    const request = fetch(input, { ...init, signal: requestController.signal })
      .then(readJson)
    return await Promise.race([request, aborted])
  } finally {
    clearTimeout(timeoutId)
    signal?.removeEventListener('abort', forwardAbort)
  }
}

export async function loadChatModels(signal?: AbortSignal): Promise<ChatModelCatalogue> {
  const data = await requestJson(
    `${SERVER_URL}/api/model`,
    {},
    signal,
    'O carregamento dos modelos excedeu o tempo limite.',
  )
  if (!data || typeof data !== 'object') throw new Error('Catálogo de modelos inválido.')
  const payload = data as Record<string, unknown>
  const current = { id: payload.current_model, label: payload.current_label }
  if (!isChatModel(current) || !Array.isArray(payload.available) || !payload.available.every(isChatModel)) {
    throw new Error('Catálogo de modelos inválido.')
  }
  return {
    current,
    models: payload.available,
    provider: readProvider(payload),
    fallbackProviderLabel: readFallbackProviderLabel(payload),
  }
}
export async function changeChatModel(id: string, signal?: AbortSignal): Promise<ChatModel> {
  const data = await requestJson(`${SERVER_URL}/api/model`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model_id: id }),
  }, signal, 'A troca de modelo excedeu o tempo limite.')
  if (!data || typeof data !== 'object') throw new Error('Confirmação de modelo inválida.')
  const payload = data as Record<string, unknown>
  const confirmed = { id: payload.current_model, label: payload.label }
  if (payload.status !== 'ok' || !isChatModel(confirmed)) {
    throw new Error(typeof payload.message === 'string' ? payload.message : 'Confirmação de modelo inválida.')
  }
  return confirmed
}
