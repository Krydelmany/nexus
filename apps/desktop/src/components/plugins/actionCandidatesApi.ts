import type { ActionCandidateDetail, ActionCandidateSummary, ActionPackageSnapshot } from 'shared-types'
import { SERVER_URL } from '../../config'

const record = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
const sha = (v: unknown) => v === null || (typeof v === 'string' && /^[a-f0-9]{64}$/.test(v))

function isSummary(v: unknown): v is ActionCandidateSummary {
  return record(v) && typeof v.run_id === 'string' && typeof v.plugin_id === 'string'
    && typeof v.status === 'string' && typeof v.attempts === 'number' && typeof v.active === 'boolean'
    && sha(v.candidate_sha256)
}

function isDetail(v: unknown): v is ActionCandidateDetail {
  return isSummary(v) && record(v) && (v.code === null || typeof v.code === 'string')
    && Array.isArray(v.attempt_log)
}

function isSnapshot(v: unknown): v is ActionPackageSnapshot {
  return record(v) && typeof v.plugin_id === 'string' && record(v.origin) && record(v.circuit)
}

async function call(path: string, init?: RequestInit): Promise<Record<string, unknown>> {
  const response = await fetch(`${SERVER_URL}${path}`, { cache: 'no-store', ...init }).catch(() => {
    throw new Error('Não foi possível falar com o Nexus Core. Confira a conexão.')
  })
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok || !record(body) || body.status !== 'ok') {
    const message = record(body) && typeof body.message === 'string' ? body.message : 'O Nexus Core recusou o pedido.'
    throw new Error(message)
  }
  return body
}

const post = (path: string, payload?: unknown) => call(path, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: payload === undefined ? undefined : JSON.stringify(payload),
})

export async function requestActionPackages(): Promise<ActionPackageSnapshot[]> {
  const body = await call('/api/actions')
  return Array.isArray(body.packages) ? body.packages.filter(isSnapshot) : []
}

export async function requestCandidates(): Promise<{ candidates: ActionCandidateSummary[]; running: string | null }> {
  const body = await call('/api/actions/candidates')
  return {
    candidates: Array.isArray(body.candidates) ? body.candidates.filter(isSummary) : [],
    running: typeof body.running === 'string' ? body.running : null,
  }
}

export async function requestCandidateDetail(runId: string): Promise<ActionCandidateDetail> {
  const body = await call(`/api/actions/candidates/${encodeURIComponent(runId)}`)
  if (!isDetail(body.candidate)) throw new Error('Resposta inválida do Nexus Core.')
  return body.candidate
}

export interface LlmModelOption { id: string; label: string }
export interface LlmProviderOption {
  id: string
  label: string
  available: boolean
  default_model: string
  models: LlmModelOption[]
}
export interface LlmOptions {
  providers: LlmProviderOption[]
  default: { provider: string; model: string }
}
export interface LlmChoice { provider: string; model: string }

function isProviderOption(v: unknown): v is LlmProviderOption {
  return record(v) && typeof v.id === 'string' && typeof v.label === 'string' && typeof v.available === 'boolean'
    && typeof v.default_model === 'string' && Array.isArray(v.models)
    && v.models.every(model => record(model) && typeof model.id === 'string' && typeof model.label === 'string')
}

/** Os mesmos provedores e modelos da tela de Configurações; o padrão é o do chat. */
export async function requestLlmOptions(): Promise<LlmOptions> {
  const body = await call('/api/actions/llm-options')
  const fallback = record(body.default) ? body.default : {}
  return {
    providers: Array.isArray(body.providers) ? body.providers.filter(isProviderOption) : [],
    default: {
      provider: typeof fallback.provider === 'string' ? fallback.provider : '',
      model: typeof fallback.model === 'string' ? fallback.model : '',
    },
  }
}

export async function startGeneration(pluginId: string, choice: LlmChoice): Promise<string> {
  const body = await post(`/api/actions/${encodeURIComponent(pluginId)}/generate`, choice)
  return String(body.run_id)
}

/** Manda o hash que a pessoa leu: se o código mudou depois, o backend recusa. */
export async function approveCandidate(runId: string, sha256: string): Promise<void> {
  await post(`/api/actions/candidates/${encodeURIComponent(runId)}/approve`, { sha256 })
}

export async function rejectCandidate(runId: string): Promise<void> {
  await post(`/api/actions/candidates/${encodeURIComponent(runId)}/reject`)
}

export interface PlaceWidgetResult { placed: boolean; message: string }

/** Põe o painel do plugin na tela do device; "já está na tela" não é erro. */
export async function placeActionWidget(pluginId: string): Promise<PlaceWidgetResult> {
  const response = await fetch(`${SERVER_URL}/api/actions/${encodeURIComponent(pluginId)}/widget`, {
    method: 'POST', cache: 'no-store',
  }).catch(() => {
    throw new Error('Não foi possível falar com o Nexus Core. Confira a conexão.')
  })
  const body: unknown = await response.json().catch(() => null)
  const message = record(body) && typeof body.message === 'string' ? body.message : null
  if (response.ok && record(body) && body.status === 'success') {
    return { placed: true, message: 'Pronto: o painel apareceu na tela.' }
  }
  if (response.ok && record(body) && body.status === 'duplicate') {
    return { placed: false, message: message ?? 'Esse painel já está na tela.' }
  }
  throw new Error(message ?? 'O Nexus Core recusou o pedido.')
}

export async function restoreReferenceCode(pluginId: string): Promise<void> {
  await post(`/api/actions/${encodeURIComponent(pluginId)}/use-reference`)
}
