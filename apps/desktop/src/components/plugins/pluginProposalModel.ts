import type { ActionProposalDetail, ActionProposalSummary, ActionScenarioStep, ActionSpecDocument } from 'shared-types'
import type { StepTone } from './pluginsModel'

/*
 * Plugin novo a partir de um pedido em português. A IA não escreve código aqui:
 * ela propõe a ficha do plugin e as situações de teste, o Nexus confere, e a
 * pessoa aprova. Só depois disso alguém (a pessoa ou a IA) escreve o código, que
 * precisa passar nessas mesmas situações.
 */

export const REQUEST_EXAMPLES = [
  'Piscar o LED 3 vezes quando eu apertar um botão',
  'Deixar o LED aceso por 10 minutos quando eu sair para o café',
  'Acender o LED enquanto a música estiver tocando',
]

const IN_PROGRESS = new Set(['writing', 'checking'])

export function isProposalInProgress(proposal: ActionProposalSummary | null | undefined): boolean {
  return !!proposal && IN_PROGRESS.has(proposal.status)
}

export interface ProposalStep {
  key: 'propose' | 'check' | 'decision'
  title: string
  tone: StepTone
  status: string
}

export function proposalSteps(proposal: ActionProposalSummary): ProposalStep[] {
  const { status } = proposal
  const finished = !IN_PROGRESS.has(status)
  const reached = status === 'awaiting-human-review' || status === 'approved' || status === 'rejected-by-human'

  const propose: ProposalStep = status === 'aborted-provider-error'
    ? { key: 'propose', title: 'A IA propõe', tone: 'failed', status: 'A IA não respondeu' }
    : status === 'unsupported'
      ? { key: 'propose', title: 'A IA propõe', tone: 'warning', status: 'Não dá para fazer' }
      : status === 'writing'
        ? { key: 'propose', title: 'A IA propõe', tone: 'waiting', status: `Pensando… (tentativa ${Math.max(1, proposal.attempts)} de 3)` }
        : { key: 'propose', title: 'A IA propõe', tone: 'done', status: proposal.attempts === 1 ? 'Proposta em 1 tentativa' : `Proposta em ${proposal.attempts} tentativas` }

  const check: ProposalStep = status === 'checking'
    ? { key: 'check', title: 'O Nexus confere', tone: 'waiting', status: 'Conferindo…' }
    : reached
      ? { key: 'check', title: 'O Nexus confere', tone: 'done', status: 'Dentro das regras' }
      : status === 'rejected-budget-exhausted'
        ? { key: 'check', title: 'O Nexus confere', tone: 'failed', status: 'Fora das regras' }
        : { key: 'check', title: 'O Nexus confere', tone: 'unknown', status: finished ? 'Não chegou aqui' : 'Ainda não' }

  const decision: ProposalStep = status === 'awaiting-human-review'
    ? { key: 'decision', title: 'Sua aprovação', tone: 'waiting', status: 'Esperando você' }
    : status === 'approved'
      ? { key: 'decision', title: 'Sua aprovação', tone: 'done', status: 'Aprovada' }
      : status === 'rejected-by-human'
        ? { key: 'decision', title: 'Sua aprovação', tone: 'failed', status: 'Recusada por você' }
        : { key: 'decision', title: 'Sua aprovação', tone: 'unknown', status: finished ? 'Não chegou aqui' : 'Ainda não' }

  return [propose, check, decision]
}

/** Uma frase do que aconteceu com o pedido. */
export function proposalHeadline(proposal: ActionProposalSummary): string {
  switch (proposal.status) {
    case 'writing': return 'A IA está montando a proposta do plugin.'
    case 'checking': return 'O Nexus está conferindo se a proposta respeita as regras.'
    case 'awaiting-human-review': return 'A proposta está pronta. Confira as situações abaixo: o código vai ter que cumprir cada uma.'
    case 'approved': return 'Você aprovou. O plugin já aparece na lista; agora falta o código.'
    case 'rejected-by-human': return 'Você recusou esta proposta. Nada foi criado.'
    case 'unsupported': return 'O Nexus não consegue fazer esse pedido.'
    case 'rejected-budget-exhausted': return 'A IA não montou uma proposta dentro das regras em 3 tentativas. Nada foi criado.'
    case 'aborted-provider-error': return 'Não foi possível falar com a IA. Nada foi criado.'
  }
}

/** 500 ms, 1 s, 1,5 s, 2 min, 1 h 30 min. */
export function durationText(ms: number): string {
  if (ms < 1000) return `${ms} ms`
  const seconds = ms / 1000
  if (seconds < 60) return `${seconds.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} s`
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return rest ? `${hours} h ${rest} min` : `${hours} h`
}

const valueText = (value: unknown) => value === true ? 'sim' : value === false ? 'não' : String(value)

const MEDIA_STATUS: Record<string, string> = {
  playing: 'a mídia toca',
  paused: 'a mídia pausa',
  none: 'a mídia some (nada tocando ou PC desconectado)',
}

const SIGNAL_NAMES: Record<string, string> = { media: 'Avisos da mídia: tocando, pausada ou sem mídia' }

function paramsText(params: Record<string, unknown> | undefined): string {
  const entries = Object.entries(params ?? {})
  return entries.length ? ` (${entries.map(([name, value]) => `${name}: ${valueText(value)}`).join(', ')})` : ''
}

/** Um passo da situação de teste, como a pessoa leria. */
export function stepSentence(step: ActionScenarioStep, spec: ActionSpecDocument): string {
  if ('press' in step) {
    const label = spec.exposed_actions.find(action => action.action_id === step.press)?.label ?? step.press
    return `Aperta "${label}"${paramsText(step.params)}`
  }
  if ('signal' in step) {
    return step.signal === 'media' ? `Quando ${MEDIA_STATUS[step.status] ?? step.status}` : `Aviso ${step.signal}: ${step.status}`
  }
  if ('advance_ms' in step) return `Espera ${durationText(step.advance_ms)}`
  const parts: string[] = []
  if (step.expect.led_on !== undefined) parts.push(step.expect.led_on ? 'LED aceso' : 'LED apagado')
  for (const [name, value] of Object.entries(step.expect.state ?? {})) parts.push(`${name} = ${valueText(value)}`)
  if (step.expect.idle !== undefined) parts.push(step.expect.idle ? 'nada marcado para depois' : 'algo marcado para depois')
  return `Confere: ${parts.join(', ')}`
}

/** O que acorda o plugin: botões e avisos do host. */
export function triggerLines(spec: ActionSpecDocument): string[] {
  const buttons = spec.exposed_actions.map(action => {
    const params = action.params.map(param => param.type === 'integer'
      ? `${param.name} de ${param.min} a ${param.max} (começa em ${param.default})`
      : `${param.name} sim/não (começa em ${valueText(param.default)})`)
    return `Botão "${action.label}"${params.length ? ` com ${params.join(' e ')}` : ''}`
  })
  const signals = (spec.listens_to ?? []).map(source => SIGNAL_NAMES[source] ?? `Avisos de ${source}`)
  return [...buttons, ...signals]
}

/** O que o plugin guarda entre um evento e outro. */
export function stateLines(spec: ActionSpecDocument): string[] {
  return spec.state_fields.map(field => field.type === 'integer'
    ? `${field.name}: número de ${field.min} a ${field.max}`
    : `${field.name}: sim ou não`)
}

/** Os limites que o host cobra deste plugin, além das regras fixas. */
export function limitLines(spec: ActionSpecDocument): string[] {
  const { limits } = spec
  const lines = [`O LED fica aceso no máximo ${durationText(limits.max_led_on_ms)} seguidos; depois o Nexus apaga e para o plugin.`]
  if (spec.exposed_actions.length) lines.push(`Um toque a cada ${durationText(limits.min_action_interval_ms)}, no mínimo.`)
  lines.push(`Pode pedir para ser acordado entre ${durationText(limits.min_wake_ms)} e ${durationText(limits.max_wake_ms)} depois.`)
  lines.push('Regra fixa do Nexus: o LED nunca pisca mais de 3 vezes por segundo.')
  return lines
}

/** Fatos técnicos do último motivo de recusa, para quem quiser ler. */
export function proposalIssueLines(detail: ActionProposalDetail | null | undefined): string[] {
  const issues = detail?.attempt_log.at(-1)?.issues ?? []
  return issues.map(issue => issue.path ? `${issue.path}: ${issue.message}` : issue.message)
}

/** Mais recente primeiro (o backend já ordena). */
export function latestProposal(proposals: ActionProposalSummary[]): ActionProposalSummary | null {
  return proposals[0] ?? null
}
