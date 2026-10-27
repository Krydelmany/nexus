import type {
  ActionCandidateDetail,
  ActionCandidateSummary,
  ActionContract,
  ActionPackageSnapshot,
  ActionProposalDetail,
  ActionProposalSummary,
  ActionSpecDocument,
} from 'shared-types'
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

function isSpec(v: unknown): v is ActionSpecDocument {
  return record(v) && record(v.identity) && Array.isArray(v.exposed_actions) && Array.isArray(v.state_fields) && record(v.limits)
}

/** Contrato como a tela usa; campos novos ausentes viram vazios em vez de derrubar a lista. */
function toContract(v: unknown): ActionContract | null {
  if (!record(v) || typeof v.plugin_id !== 'string' || typeof v.title !== 'string'
    || typeof v.has_reference !== 'boolean' || !isSpec(v.spec)) return null
  const titles = record(v.scenario_titles) ? v.scenario_titles : {}
  return {
    plugin_id: v.plugin_id,
    title: v.title,
    has_reference: v.has_reference,
    origin: v.origin === 'proposal' ? 'proposal' : 'shipped',
    request: typeof v.request === 'string' ? v.request : null,
    description: typeof v.description === 'string' ? v.description : null,
    scenario_titles: Object.fromEntries(Object.entries(titles).filter((entry): entry is [string, string] => typeof entry[1] === 'string')),
    spec: v.spec,
  }
}

function isProposalSummary(v: unknown): v is ActionProposalSummary {
  return record(v) && typeof v.proposal_id === 'string' && typeof v.request === 'string'
    && typeof v.status === 'string' && typeof v.attempts === 'number' && sha(v.proposal_sha256)
}

function isProposalDetail(v: unknown): v is ActionProposalDetail {
  return isProposalSummary(v) && record(v) && (v.proposal === null || record(v.proposal)) && Array.isArray(v.attempt_log)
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

export interface ActionPackagesState {
  packages: ActionPackageSnapshot[]
  contracts: ActionContract[]
}

export async function requestActionPackages(): Promise<ActionPackagesState> {
  const body = await call('/api/actions')
  return {
    packages: Array.isArray(body.packages) ? body.packages.filter(isSnapshot) : [],
    contracts: Array.isArray(body.contracts)
      ? body.contracts.map(toContract).filter((item): item is ActionContract => item !== null)
      : [],
  }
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

export async function requestProposals(): Promise<{ proposals: ActionProposalSummary[]; running: string | null }> {
  const body = await call('/api/actions/proposals')
  return {
    proposals: Array.isArray(body.proposals) ? body.proposals.filter(isProposalSummary) : [],
    running: typeof body.running === 'string' ? body.running : null,
  }
}

export async function requestProposalDetail(proposalId: string): Promise<ActionProposalDetail> {
  const body = await call(`/api/actions/proposals/${encodeURIComponent(proposalId)}`)
  if (!isProposalDetail(body.proposal)) throw new Error('Resposta inválida do Nexus Core.')
  return body.proposal
}

/** O pedido em português vira uma proposta (chamada real à IA). Nada roda antes da aprovação. */
export async function startProposal(request: string, choice: LlmChoice): Promise<string> {
  const body = await post('/api/actions/proposals', { request, ...choice })
  return String(body.proposal_id)
}

/** Manda o hash da proposta que a pessoa leu; se ela mudou depois, o backend recusa. */
export async function approveProposal(proposalId: string, sha256: string): Promise<void> {
  await post(`/api/actions/proposals/${encodeURIComponent(proposalId)}/approve`, { sha256 })
}

export async function rejectProposal(proposalId: string): Promise<void> {
  await post(`/api/actions/proposals/${encodeURIComponent(proposalId)}/reject`)
}

/** Código escrito pela pessoa: passa pelas mesmas conferências, sem chamar a IA. */
export async function submitPastedCode(pluginId: string, code: string): Promise<string> {
  const body = await post(`/api/actions/${encodeURIComponent(pluginId)}/paste`, { code })
  return String(body.run_id)
}

/** Passa o LED para este plugin; o que estava com ele apaga antes. */
export async function activatePlugin(pluginId: string): Promise<void> {
  await post(`/api/actions/${encodeURIComponent(pluginId)}/activate`)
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
