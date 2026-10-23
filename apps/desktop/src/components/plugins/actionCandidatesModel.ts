import type { ActionCandidateDetail, ActionCandidateSummary } from 'shared-types'
import type { StepTone } from './pluginsModel'

/*
 * Versões escritas pela IA para plugins de botão. A jornada tem 4 etapas, na
 * ordem em que acontecem: a IA escreve, o host confere as regras do código,
 * o host testa no simulador e, por fim, uma pessoa decide.
 */

export const MAX_ATTEMPTS = 3

export type CandidateStepKey = 'write' | 'rules' | 'test' | 'decision'

export interface CandidateStep {
  key: CandidateStepKey
  title: string
  tone: StepTone
  status: string
}

const SCENARIO_LABELS: Record<string, string> = {
  'start-turns-led-on': 'Iniciar acende o LED',
  'countdown-uses-elapsed-time': 'A contagem usa o tempo real',
  'end-blinks-three-times-then-off': 'No fim pisca 3 vezes e apaga',
  'stop-turns-led-off': 'Parar apaga o LED',
  'restart-while-active': 'Iniciar de novo no meio do foco',
  'stop-while-blinking': 'Parar enquanto pisca',
  'stop-when-idle': 'Parar com tudo apagado',
  'longest-focus': 'Foco máximo de 60 min',
}

export function scenarioText(id: string): string {
  return SCENARIO_LABELS[id] ?? id
}

export const IN_PROGRESS = new Set(['writing', 'checking', 'testing'])

export function isInProgress(candidate: ActionCandidateSummary | null | undefined): boolean {
  return !!candidate && IN_PROGRESS.has(candidate.status)
}

/** Mais recente primeiro (o backend já ordena; aqui só filtramos o plugin). */
export function latestCandidate(candidates: ActionCandidateSummary[], pluginId: string): ActionCandidateSummary | null {
  return candidates.find(candidate => candidate.plugin_id === pluginId) ?? null
}

function attemptsText(count: number): string {
  return count === 1 ? '1 tentativa' : `${count} tentativas`
}

export function candidateSteps(candidate: ActionCandidateSummary, detail?: ActionCandidateDetail | null): CandidateStep[] {
  const { status } = candidate
  const lastPolicy = detail?.attempt_log.at(-1)?.source_policy ?? null
  const finished = !IN_PROGRESS.has(status)

  const write: CandidateStep = status === 'aborted-provider-error'
    ? { key: 'write', title: 'A IA escreve', tone: 'failed', status: 'A IA não respondeu' }
    : status === 'writing'
      ? { key: 'write', title: 'A IA escreve', tone: 'waiting', status: `Escrevendo… (tentativa ${Math.max(1, candidate.attempts)} de ${MAX_ATTEMPTS})` }
      : { key: 'write', title: 'A IA escreve', tone: 'done', status: `Escrito em ${attemptsText(candidate.attempts)}` }

  const rules: CandidateStep = status === 'checking'
    ? { key: 'rules', title: 'Regras do código', tone: 'waiting', status: 'Conferindo…' }
    : status === 'writing' || status === 'aborted-provider-error'
      ? { key: 'rules', title: 'Regras do código', tone: 'unknown', status: 'Ainda não' }
      : lastPolicy !== 'failed' && (candidate.conformance || lastPolicy === 'passed')
        ? { key: 'rules', title: 'Regras do código', tone: 'done', status: 'Nada proibido' }
        : { key: 'rules', title: 'Regras do código', tone: 'failed', status: 'Usou algo proibido' }

  const conformance = candidate.conformance
  const test: CandidateStep = status === 'testing'
    ? { key: 'test', title: 'Teste no simulador', tone: 'waiting', status: 'Testando…' }
    : !conformance
      ? { key: 'test', title: 'Teste no simulador', tone: 'unknown', status: 'Ainda não' }
      : {
          key: 'test',
          title: 'Teste no simulador',
          tone: conformance.status === 'passed' ? 'done' : 'failed',
          status: `${conformance.summary.passed} de ${conformance.summary.total} situações passaram`,
        }

  const decision: CandidateStep = status === 'awaiting-human-review'
    ? { key: 'decision', title: 'Sua aprovação', tone: 'waiting', status: 'Esperando você' }
    : status === 'approved'
      ? { key: 'decision', title: 'Sua aprovação', tone: 'done', status: candidate.active ? 'Aprovado e rodando' : 'Aprovado' }
      : status === 'rejected-by-human'
        ? { key: 'decision', title: 'Sua aprovação', tone: 'failed', status: 'Recusado por você' }
        : finished
          ? { key: 'decision', title: 'Sua aprovação', tone: 'unknown', status: 'Não chegou aqui' }
          : { key: 'decision', title: 'Sua aprovação', tone: 'unknown', status: 'Ainda não' }

  return [write, rules, test, decision]
}

/** Uma frase do que aconteceu, para quem não acompanha o fluxo. */
export function candidateHeadline(candidate: ActionCandidateSummary): string {
  switch (candidate.status) {
    case 'writing': return 'A IA está escrevendo o código.'
    case 'checking': return 'O Nexus está conferindo as regras do código.'
    case 'testing': return 'O Nexus está testando o código num LED simulado.'
    case 'awaiting-human-review': return 'O código passou nos testes. Agora é com você: leia e decida.'
    case 'approved': return candidate.active ? 'Você aprovou. Este é o código que está rodando.' : 'Você aprovou esta versão, mas outra está rodando agora.'
    case 'rejected-by-human': return 'Você recusou esta versão. Ela nunca rodou fora do teste.'
    case 'rejected-budget-exhausted': return `A IA não acertou em ${MAX_ATTEMPTS} tentativas. Nada foi instalado.`
    case 'aborted-provider-error': return 'Não foi possível falar com a IA. Nada foi instalado.'
  }
}

/**
 * Escolha inicial: a última usada aqui, senão a do chat, senão o primeiro
 * provedor com chave. Nunca devolve um provedor sem chave nem um modelo de outro.
 */
export function initialChoice(
  providers: { id: string; available: boolean; default_model: string; models: { id: string }[] }[],
  preferred: { provider: string; model: string }[],
): { provider: string; model: string } | null {
  for (const wish of preferred) {
    const entry = providers.find(item => item.id === wish.provider && item.available)
    if (!entry) continue
    const model = entry.models.some(item => item.id === wish.model) ? wish.model : entry.default_model
    return { provider: entry.id, model }
  }
  const first = providers.find(item => item.available)
  return first ? { provider: first.id, model: first.default_model } : null
}

export function shortSha(sha: string | null | undefined): string {
  return sha ? `${sha.slice(0, 12)}…` : '—'
}
