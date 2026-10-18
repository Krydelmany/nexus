import type {
  CatalogPackage,
  PluginDeploymentState,
  PluginReviewCapability,
  PluginReviewPolicy,
  PluginVersion,
  PluginVersionState,
} from 'shared-types'
import { newestVersionFirst } from './pluginCatalogApi'

/**
 * Traduz o catálogo de pacotes para a jornada de um plugin: contrato → pacote →
 * avaliação → aprovação → execução → segurança. Tudo aqui é derivado do que o
 * backend registrou; o que não foi registrado aparece como desconhecido, nunca
 * como sucesso.
 */

export type StepKey = 'contract' | 'package' | 'assessment' | 'approval' | 'execution' | 'safety'
export type StepTone = 'done' | 'waiting' | 'warning' | 'failed' | 'unknown'

export interface JourneyStep {
  key: StepKey
  title: string
  /** Uma frase sobre o que a etapa é, para quem não conhece o fluxo. */
  explain: string
  tone: StepTone
  status: string
}

export type PackageAuthor = 'human' | 'llm'

export const VERSION_LABELS: Record<PluginVersionState, string> = {
  draft: 'Rascunho', tested: 'Testada', approved: 'Aprovada', quarantined: 'Em quarentena', retired: 'Retirada',
}

export const DEPLOYMENT_LABELS: Record<PluginDeploymentState, string> = {
  active: 'Selecionada para rodar', degraded: 'Degradada', disabled: 'Desativada', recovering: 'Em recuperação',
}

const REASONS: Record<string, string> = {
  'package-staged': 'Pacote registrado para preparação.',
  'assurance-passed': 'A avaliação registrada passou nas verificações.',
  'assurance-failed': 'A avaliação registrada falhou.',
  'host-approved': 'Aprovação explícita registrada no host.',
  'host-retired': 'Versão retirada pelo operador.',
  'artifact-integrity-failed': 'A integridade do pacote falhou na verificação registrada.',
  'runtime-violation-limit': 'Limite de violações atingido; versão bloqueada.',
  'deployment-activated': 'Versão selecionada para execução.',
  'deployment-disabled': 'Seleção de execução desativada.',
  'deployment-recovered': 'Recuperação registrada pelo host.',
  'deployment-rolled-back': 'Retorno à versão anterior registrado.',
  'provider-unavailable': 'Um recurso necessário estava indisponível.',
  'safe-state-unconfirmed': 'Estado seguro não confirmado; execução e retorno bloqueados.',
  'session-interrupted': 'A sessão anterior foi interrompida.',
  'runtime-stopped': 'Parada do executor registrada.',
  'cycle-completed': 'Último ciclo registrado concluído.',
}

/** `Object.hasOwn` evita que códigos como "constructor" virem texto herdado. */
export function reasonText(code: string): string | null {
  return Object.hasOwn(REASONS, code) ? REASONS[code] : null
}

const CAPABILITIES: Record<string, string> = {
  'sensor:dht22/read': 'Ler temperatura e umidade do sensor DHT22',
  'actuator:led/set': 'Ligar e desligar o LED de status',
}

export function capabilityLabel(capability: Pick<PluginReviewCapability, 'capability' | 'operation'>): string | null {
  const key = `${capability.capability}/${capability.operation}`
  return Object.hasOwn(CAPABILITIES, key) ? CAPABILITIES[key] : null
}

const FAILURE_BEHAVIOR: Record<string, string> = {
  reject_installation: 'instalação recusada',
  safe_state_and_degrade: 'LED desligado e ciclo degradado',
}

export function failureBehavior(code: string): string | null {
  return Object.hasOwn(FAILURE_BEHAVIOR, code) ? FAILURE_BEHAVIOR[code] : null
}

/** Famílias de situação que o host testa antes de qualquer aprovação. */
const SCENARIOS: Record<string, string> = {
  nominal: 'Funcionamento normal',
  'threshold-boundary': 'Temperatura exatamente no limiar',
  'actuator-confirmation-failure': 'LED não confirma o comando',
  'binding-mismatch': 'Hardware ligado diferente do contrato',
  'capability-mismatch': 'Pedido de recurso não permitido',
  'crash-safe-state': 'Plugin trava no meio do ciclo',
  'freshness-stale': 'Leitura velha demais',
  'malformed-response': 'Resposta do sensor corrompida',
  'missing-reading': 'Sensor sem leitura',
  'nan-reading': 'Sensor devolve valor inválido',
  'out-of-range': 'Temperatura fora da faixa possível',
  'provider-timeout': 'Sensor demora demais para responder',
  'provider-unavailable': 'Sensor desconectado',
  'rate-limit': 'Comandos em excesso',
  'unit-mismatch': 'Unidade errada (°F no lugar de °C)',
}

export function scenarioLabel(family: string): string | null {
  return Object.hasOwn(SCENARIOS, family) ? SCENARIOS[family] : null
}

const CONDITIONS: Record<string, string> = {
  B1: 'Regras escritas à mão, separadas do contrato (B1)',
  B2: 'Regras geradas a partir do contrato (B2)',
  B3: 'Regras geradas com verificação adicional (B3)',
}

export function conditionLabel(condition: string): string | null {
  return Object.hasOwn(CONDITIONS, condition) ? CONDITIONS[condition] : null
}

const UNITS: Record<string, string> = { Cel: '°C', '[degF]': '°F', '%RH': '%' }
const COMPARISONS: Record<string, string> = { gte: '≥', gt: '>', lte: '≤', lt: '<' }

export function unitLabel(unit: string): string {
  return Object.hasOwn(UNITS, unit) ? UNITS[unit] : unit
}

export function thresholdLabel(policy: Pick<PluginReviewPolicy, 'comparison' | 'temperature_threshold' | 'temperature_unit'>): string {
  const comparison = Object.hasOwn(COMPARISONS, policy.comparison) ? COMPARISONS[policy.comparison] : policy.comparison
  return `${comparison} ${policy.temperature_threshold} ${unitLabel(policy.temperature_unit)}`
}

export function formatDuration(ms: number): string {
  if (ms >= 1000 && ms % 100 === 0) return `${(ms / 1000).toLocaleString('pt-BR')} s`
  return `${ms} ms`
}

export function shortHash(hash: string): string {
  return hash.slice(0, 12)
}

export function packageAuthor(packageId: string): PackageAuthor | null {
  if (/-human$/.test(packageId)) return 'human'
  if (/-(llm|candidate)$/.test(packageId)) return 'llm'
  return null
}

/** "thermal-guardian-human" → "Thermal Guardian"; o sufixo de autoria vira um selo à parte. */
export function packageTitle(packageId: string): string {
  const base = packageId.replace(/-(human|llm|candidate)$/, '')
  return base.split(/[-_.]+/).filter(Boolean).map(word => word[0].toUpperCase() + word.slice(1)).join(' ')
}

/** A versão em foco: a selecionada para rodar, senão a mais nova. */
export function defaultVersion(pkg: CatalogPackage): PluginVersion {
  const active = pkg.versions.find(version => version.version === pkg.deployment?.active_version)
  return active ?? [...pkg.versions].sort(newestVersionFirst)[0]
}

function contractStep(version: PluginVersion): JourneyStep {
  const base = { key: 'contract' as const, title: 'Contrato', explain: 'O que o plugin pode fazer, decidido antes de existir código.' }
  return version.review
    ? { ...base, tone: 'done', status: 'Definido' }
    : { ...base, tone: 'unknown', status: 'Não exibido para esta versão' }
}

function packageStep(version: PluginVersion): JourneyStep {
  const base = { key: 'package' as const, title: 'Pacote', explain: 'O código que vai rodar, identificado por uma impressão digital.' }
  return version.last_reason === 'artifact-integrity-failed'
    ? { ...base, tone: 'failed', status: 'Código alterado depois do registro' }
    : { ...base, tone: 'done', status: `Versão ${version.version}` }
}

function assessmentStep(version: PluginVersion): JourneyStep {
  const base = { key: 'assessment' as const, title: 'Avaliação', explain: 'O host testa o código em situações normais e de falha.' }
  if (!version.assessment) return { ...base, tone: 'waiting', status: 'Ainda não avaliado' }
  return version.assessment.status === 'passed'
    ? { ...base, tone: 'done', status: 'Passou' }
    : { ...base, tone: 'failed', status: 'Reprovado' }
}

function approvalStep(version: PluginVersion): JourneyStep {
  const base = { key: 'approval' as const, title: 'Aprovação', explain: 'Uma pessoa autoriza a versão; passar na avaliação não basta.' }
  switch (version.state) {
    case 'approved': return { ...base, tone: 'done', status: 'Aprovado' }
    case 'tested': return { ...base, tone: 'waiting', status: 'Aguardando aprovação' }
    case 'draft': return { ...base, tone: 'waiting', status: 'Aguardando avaliação' }
    case 'quarantined': return { ...base, tone: 'failed', status: 'Bloqueado em quarentena' }
    case 'retired': return { ...base, tone: 'unknown', status: 'Retirado' }
  }
}

function executionStep(pkg: CatalogPackage, version: PluginVersion): JourneyStep {
  const base = { key: 'execution' as const, title: 'Execução', explain: 'O plugin roda isolado e só fala com o hardware pelo broker.' }
  const deployment = pkg.deployment
  if (!deployment || deployment.active_version !== version.version) {
    return { ...base, tone: 'waiting', status: deployment?.previous_version === version.version ? 'Versão anterior' : 'Não selecionado' }
  }
  switch (deployment.state) {
    case 'active': return { ...base, tone: 'done', status: 'Selecionado para rodar' }
    case 'degraded': return { ...base, tone: 'warning', status: 'Degradado' }
    case 'recovering': return { ...base, tone: 'warning', status: 'Em recuperação' }
    case 'disabled': return { ...base, tone: 'waiting', status: 'Desativado' }
  }
}

function safetyStep(pkg: CatalogPackage, version: PluginVersion): JourneyStep {
  const base = { key: 'safety' as const, title: 'Segurança', explain: 'Se algo falha, o host desliga o LED e pode isolar o plugin.' }
  if (version.state === 'quarantined') return { ...base, tone: 'failed', status: 'Em quarentena' }
  if (pkg.deployment?.active_version === version.version && pkg.deployment.last_reason === 'safe-state-unconfirmed') {
    return { ...base, tone: 'failed', status: 'Estado seguro não confirmado' }
  }
  return version.review
    ? { ...base, tone: 'done', status: `LED desliga em até ${formatDuration(version.review.policy.safe_state_timeout_ms)}` }
    : { ...base, tone: 'unknown', status: 'Regras não exibidas para esta versão' }
}

export function journey(pkg: CatalogPackage, version: PluginVersion): JourneyStep[] {
  return [
    contractStep(version),
    packageStep(version),
    assessmentStep(version),
    approvalStep(version),
    executionStep(pkg, version),
    safetyStep(pkg, version),
  ]
}
