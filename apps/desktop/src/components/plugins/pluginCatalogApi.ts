import type { CatalogPackage, PluginCatalog, PluginDeployment, PluginVersion } from 'shared-types'
import { SERVER_URL } from '../../config'

const record = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
const version = (v: unknown): v is string => typeof v === 'string' && /^\d+\.\d+\.\d+$/.test(v)
const revision = (v: unknown) => typeof v === 'number' && Number.isSafeInteger(v) && v > 0
const reason = (v: unknown) => typeof v === 'string' && /^[a-z0-9-]{1,64}$/.test(v)
const hash = (v: unknown): v is string => typeof v === 'string' && /^[a-f0-9]{64}$/.test(v)
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every(value => typeof value === 'string')
const integer = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v)
function isReview(v: unknown): boolean {
  if (!record(v) || !Array.isArray(v.capabilities) || !Array.isArray(v.providers) || !record(v.policy) || !record(v.evidence)
    || !strings(v.widget_types) || !strings(v.state_fields) || !strings(v.required_scenario_families)
    || typeof v.oracle_contract_version !== 'string' || !Array.isArray(v.exposed_actions) || v.exposed_actions.length !== 0) return false
  const policy = v.policy, evidence = v.evidence
  return v.capabilities.every(capability => record(capability) && typeof capability.requirement_id === 'string'
    && typeof capability.capability === 'string' && typeof capability.operation === 'string'
    && typeof capability.required === 'boolean' && typeof capability.unavailable_at_install === 'string'
    && typeof capability.unavailable_at_runtime === 'string')
    && v.providers.every(provider => record(provider) && typeof provider.requirement_id === 'string'
      && typeof provider.provider_binding_id === 'string' && version(provider.provider_api_version))
    && ['temperature_unit', 'comparison', 'safe_state_requirement_id', 'safe_state_operation'].every(key => typeof policy[key] === 'string')
    && ['temperature_valid_min', 'temperature_valid_max', 'sampling_min_interval_ms', 'freshness_ttl_ms', 'read_timeout_ms', 'temperature_threshold', 'actuation_min_interval_ms', 'actuation_timeout_ms', 'safe_state_timeout_ms'].every(key => integer(policy[key]))
    && typeof policy.confirmation_required === 'boolean' && typeof policy.safe_state_on === 'boolean'
    && typeof evidence.status === 'string' && ['passed', 'failed'].includes(evidence.status)
    && typeof evidence.condition === 'string' && typeof evidence.policy_origin === 'string'
    && ['package_sha256', 'provider_binding_sha256', 'suite_sha256', 'pluginspec_sha256', 'backend_sha256', 'artifact_sha256'].every(key => hash(evidence[key]))
}
function isVersion(v: unknown): v is PluginVersion {
  if (!record(v) || !version(v.version) || !revision(v.revision) || !reason(v.last_reason)
    || typeof v.state !== 'string' || !['draft', 'tested', 'approved', 'quarantined', 'retired'].includes(v.state)) return false
  if ('review' in v && v.review !== null && !isReview(v.review)) delete v.review
  const a = v.assessment
  return (a === null || (record(a) && typeof a.status === 'string' && ['passed', 'failed'].includes(a.status)
    && typeof a.created_at === 'string' && Number.isFinite(Date.parse(a.created_at))
    && Array.isArray(a.verification_codes) && a.verification_codes.every(c => typeof c === 'string')))
}
function isDeployment(v: unknown): v is PluginDeployment | null {
  return v === null || (record(v) && revision(v.revision) && reason(v.last_reason)
    && typeof v.state === 'string' && ['active', 'degraded', 'disabled', 'recovering'].includes(v.state)
    && (v.active_version === null || version(v.active_version))
    && (v.previous_version === null || version(v.previous_version)))
}
function isPackage(v: unknown): v is CatalogPackage {
  if (!record(v) || !Array.isArray(v.versions) || !v.versions.every(isVersion)) return false
  const versions = v.versions
  return typeof v.package_id === 'string' && /^[a-z0-9][a-z0-9._-]{0,127}$/.test(v.package_id)
    && versions.length > 0
    && new Set(versions.map(entry => entry.version)).size === versions.length
    && isDeployment(v.deployment)
    && [v.deployment?.active_version, v.deployment?.previous_version].every(selected =>
      selected == null || versions.some(entry => entry.version === selected))
}
export function isPluginCatalog(v: unknown): v is PluginCatalog {
  return record(v) && v.status === 'ok' && v.code === 'catalog-read' && typeof v.message === 'string'
    && v.host_availability === 'not-observed' && Array.isArray(v.packages) && v.packages.every(isPackage)
    && new Set(v.packages.map(p => p.package_id)).size === v.packages.length
}
export async function requestPluginCatalog(signal: AbortSignal): Promise<PluginCatalog> {
  const response = await fetch(`${SERVER_URL}/api/plugins`, { signal, cache: 'no-store' }).catch(cause => {
    if (signal.aborted) throw cause
    throw new Error('Não foi possível consultar o catálogo. Confira a conexão e tente atualizar.')
  })
  if (response.status === 401 || response.status === 403) throw new Error('Acesso recusado. Confira o token de acesso do Desktop.')
  if (response.status === 503) {
    const body: unknown = await response.json().catch(() => null)
    const code = record(body) && reason(body.code) ? ` Código: ${body.code}.` : ''
    throw new Error(`Armazenamento do catálogo indisponível. Tente atualizar novamente.${code}`)
  }
  if (!response.ok) throw new Error('Não foi possível consultar o catálogo. Confira a conexão e tente atualizar.')
  const body: unknown = await response.json().catch(() => null)
  if (!isPluginCatalog(body)) throw new Error('Resposta inválida do catálogo. Tente atualizar; se persistir, confira o backend.')
  return body
}
/** Compare numeric segments without losing precision on large version numbers. */
export function newestVersionFirst(a: PluginVersion, b: PluginVersion): number {
  for (let i = 0; i < 3; i++) {
    const left = BigInt(a.version.split('.')[i]), right = BigInt(b.version.split('.')[i])
    if (left !== right) return left > right ? -1 : 1
  }
  return a.version.localeCompare(b.version)
}
