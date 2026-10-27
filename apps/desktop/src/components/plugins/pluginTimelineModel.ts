import type { ActionCandidateSummary, ActionContract, ActionPackageSnapshot, ActionProposalSummary } from 'shared-types'
import { faultText, isSettled, MAX_ATTEMPTS } from './actionCandidatesModel'

/*
 * A linha do tempo de um plugin, do pedido até o LED. Cada etapa diz o que
 * aconteceu (passado), o que está acontecendo (agora) ou o que vai acontecer
 * (futuro, em cinza): assim a própria tela explica o caminho, sem um texto
 * separado. A tela põe o conteúdo de cada etapa (código, decisão, botões) pelo
 * `key`; aqui ficam só o título, o tom e a frase.
 */

export type TimelineTone = 'done' | 'current' | 'working' | 'failed' | 'warning' | 'future'

export type PluginTimelineKey =
  | 'origin' | 'contract' | 'code' | 'missing' | 'running' | 'rejected'
  | 'new-write' | 'new-check' | 'new-decision' | 'next'

export interface TimelineEntry<K extends string = string> {
  key: K
  title: string
  tone: TimelineTone
  text: string
  /** Quando aconteceu (ISO), se o Core registrou. */
  when?: string | null
}

const tries = (count: number) => count === 1 ? '1 tentativa' : `${count} tentativas`

function situations(contract: ActionContract): string {
  const total = Object.keys(contract.scenario_titles).length
  return total
    ? `${total} situações de teste que qualquer código precisa cumprir.`
    : 'Situações de teste que qualquer código precisa cumprir.'
}

/** O código que roda hoje, numa etapa só. */
function codeEntry(snapshot: ActionPackageSnapshot): TimelineEntry<PluginTimelineKey> {
  const { origin } = snapshot
  if (origin.author === 'llm') {
    return { key: 'code', title: 'Código da IA, aprovado por você', tone: 'done', when: origin.approved_at ?? null,
      text: 'Passou na conferência e em todas as situações de teste.' }
  }
  if (origin.run_id) {
    return { key: 'code', title: 'Seu código, aprovado', tone: 'done', when: origin.approved_at ?? null,
      text: 'Passou na conferência e em todas as situações de teste.' }
  }
  return { key: 'code', title: 'Código original do Nexus', tone: 'done', text: 'Escrito por pessoa e testado nas mesmas situações.' }
}

function runningEntry(snapshot: ActionPackageSnapshot, ledOwnerTitle: string | null): TimelineEntry<PluginTimelineKey> {
  if (snapshot.fault) {
    return { key: 'running', title: 'Parado por segurança', tone: 'failed', text: `O Nexus apagou o LED: o plugin ${faultText(snapshot.fault)}.` }
  }
  if (snapshot.owns_led) {
    const lit = snapshot.circuit.led_on === true ? 'aceso' : snapshot.circuit.led_on === false ? 'apagado' : 'sem confirmação'
    return { key: 'running', title: 'Rodando, com o LED', tone: 'done', text: `O LED está ${lit} agora.` }
  }
  return {
    key: 'running', title: 'Instalado, sem o LED', tone: 'warning',
    text: `O LED está com ${ledOwnerTitle ?? 'outro plugin'}. Este só roda depois que você passar o LED para ele.`,
  }
}

/** Uma versão nova ainda sem decisão: escrita, conferência e a sua aprovação. */
function pendingEntries(candidate: ActionCandidateSummary): TimelineEntry<PluginTimelineKey>[] {
  const { status } = candidate
  const conformance = candidate.conformance
  const passed = conformance ? `${conformance.summary.passed} de ${conformance.summary.total} situações passaram.` : ''

  const write: TimelineEntry<PluginTimelineKey> = candidate.author === 'human'
    ? { key: 'new-write', title: 'Você escreveu um código novo', tone: 'done', when: candidate.created_at, text: 'Colado aqui, sem passar pela IA.' }
    : status === 'writing'
      ? { key: 'new-write', title: 'A IA está escrevendo', tone: 'working', when: candidate.created_at,
          text: `Tentativa ${Math.max(1, candidate.attempts)} de ${MAX_ATTEMPTS}…` }
      : status === 'aborted-provider-error'
        ? { key: 'new-write', title: 'A IA não respondeu', tone: 'failed', when: candidate.created_at, text: 'Nada foi instalado.' }
        : { key: 'new-write', title: 'A IA escreveu um código novo', tone: 'done', when: candidate.created_at,
            text: `Em ${tries(candidate.attempts)}${candidate.model ? `, com ${candidate.model}` : ''}.` }

  const check: TimelineEntry<PluginTimelineKey> | null =
    status === 'writing' ? { key: 'new-check', title: 'O Nexus confere e testa', tone: 'future', text: 'Procura o que é proibido e testa num LED simulado.' }
    : status === 'checking' ? { key: 'new-check', title: 'O Nexus está conferindo', tone: 'working', text: 'Procurando o que o código não pode usar…' }
    : status === 'testing' ? { key: 'new-check', title: 'O Nexus está testando', tone: 'working', text: 'Rodando as situações num LED simulado…' }
    : status === 'awaiting-human-review' ? { key: 'new-check', title: 'O Nexus conferiu e testou', tone: 'done', text: `Nada proibido. ${passed}` }
    : status === 'rejected-checks-failed' || status === 'rejected-budget-exhausted'
      ? { key: 'new-check', title: 'Não passou na conferência', tone: 'failed',
          text: `${passed || 'Usou algo que não é permitido.'} Nada foi instalado.`.trim() }
    : status === 'aborted-host-error' ? { key: 'new-check', title: 'O Nexus não conseguiu conferir', tone: 'failed', text: 'Nada foi instalado.' }
    : null

  const decision: TimelineEntry<PluginTimelineKey> | null =
    status === 'awaiting-human-review'
      ? { key: 'new-decision', title: 'Sua aprovação', tone: 'current',
          text: candidate.author === 'human' ? 'Passar nos testes não basta: leia mais uma vez e decida.' : 'A IA não aprova o próprio código. Leia e decida.' }
      : ['writing', 'checking', 'testing'].includes(status)
        ? { key: 'new-decision', title: 'Sua aprovação', tone: 'future', text: 'Você lê o código e decide se ele substitui o que está rodando.' }
        : null

  return [write, check, decision].filter((entry): entry is TimelineEntry<PluginTimelineKey> => entry !== null)
}

/** O caminho de um plugin: de onde veio, o código que roda, o LED e a versão nova, se houver. */
export function pluginTimeline(
  contract: ActionContract,
  snapshot: ActionPackageSnapshot | null,
  candidate: ActionCandidateSummary | null,
  ledOwnerTitle: string | null = null,
): TimelineEntry<PluginTimelineKey>[] {
  const entries: TimelineEntry<PluginTimelineKey>[] = [
    contract.request
      ? { key: 'origin', title: 'Você pediu', tone: 'done', text: `“${contract.request}”` }
      : { key: 'origin', title: 'Plugin do Nexus', tone: 'done', text: 'Vem pronto com o Nexus.' },
    contract.origin === 'proposal'
      ? { key: 'contract', title: 'A IA propôs e você aprovou', tone: 'done', text: situations(contract) }
      : { key: 'contract', title: 'Regras e testes combinados', tone: 'done', text: situations(contract) },
  ]
  const pending = candidate && !isSettled(candidate) ? candidate : null
  const failed = pending && ['rejected-checks-failed', 'rejected-budget-exhausted', 'aborted-provider-error', 'aborted-host-error'].includes(pending.status)

  if (snapshot) {
    entries.push(codeEntry(snapshot))
    if (candidate?.status === 'rejected-by-human') {
      entries.push({ key: 'rejected', title: 'Você recusou uma versão nova', tone: 'failed', when: candidate.created_at, text: 'Ela nunca rodou fora do teste.' })
    }
    entries.push(runningEntry(snapshot, ledOwnerTitle))
  } else if (!pending) {
    entries.push({ key: 'missing', title: 'Falta o código', tone: 'current', text: 'Escreva o seu ou peça à IA. Ele vai ter que cumprir as situações de teste.' })
  }

  if (pending) entries.push(...pendingEntries(pending))

  if (!snapshot && !failed && pending) {
    entries.push({ key: 'running', title: 'Rodando', tone: 'future', text: 'Depois que você aprovar, o plugin fica com o LED.' })
  }
  if (snapshot && !pending) {
    entries.push({ key: 'next', title: 'Versão nova', tone: 'future', text: 'Quer mudar o comportamento? Peça à IA ou escreva o seu código.' })
  }
  if (failed) {
    entries.push({ key: 'next', title: 'Tentar de novo', tone: 'current', text: 'Corrija o código ou peça outra versão à IA.' })
  }
  return entries
}

export type ProposalTimelineKey = 'describe' | 'propose' | 'approve' | 'code'

/** O caminho de um plugin novo: descrever, a IA propor, você aprovar e, depois, o código. */
export function proposalTimeline(proposal: ActionProposalSummary | null): TimelineEntry<ProposalTimelineKey>[] {
  const status = proposal?.status
  const describe: TimelineEntry<ProposalTimelineKey> = proposal
    ? { key: 'describe', title: 'Você pediu', tone: 'done', when: proposal.created_at, text: `“${proposal.request}”` }
    : { key: 'describe', title: 'Diga o que o LED deve fazer', tone: 'current', text: 'Em português, do seu jeito.' }

  const propose: TimelineEntry<ProposalTimelineKey> =
    !proposal ? { key: 'propose', title: 'A IA propõe como ele funciona', tone: 'future', text: 'Ela escreve as regras e as situações de teste. Ainda sem código.' }
    : status === 'writing' ? { key: 'propose', title: 'A IA está pensando', tone: 'working', text: `Tentativa ${Math.max(1, proposal.attempts)} de 3…` }
    : status === 'checking' ? { key: 'propose', title: 'O Nexus está conferindo a proposta', tone: 'working', text: 'Vendo se ela respeita as regras do LED…' }
    : status === 'unsupported' ? { key: 'propose', title: 'O Nexus não consegue fazer isso', tone: 'warning', text: proposal.unsupported_reason ?? 'O pedido está fora do que o LED faz.' }
    : status === 'rejected-budget-exhausted' ? { key: 'propose', title: 'A IA não acertou as regras', tone: 'failed', text: 'Em 3 tentativas a proposta saiu fora das regras. Nada foi criado.' }
    : status === 'aborted-provider-error' ? { key: 'propose', title: 'A IA não respondeu', tone: 'failed', text: 'Nada foi criado. Tente de novo ou troque a IA.' }
    : status === 'rejected-by-human' ? { key: 'propose', title: 'A IA propôs', tone: 'done', text: proposal.summary_pt ?? '' }
    : { key: 'propose', title: 'A IA propôs como ele funciona', tone: 'done', text: 'Confira o resumo e as situações de teste.' }

  const approve: TimelineEntry<ProposalTimelineKey> =
    status === 'awaiting-human-review' ? { key: 'approve', title: 'Sua aprovação', tone: 'current', text: 'A IA não aprova a própria proposta. Só você decide.' }
    : status === 'approved' ? { key: 'approve', title: 'Você aprovou', tone: 'done', text: 'O plugin já está na lista.' }
    : status === 'rejected-by-human' ? { key: 'approve', title: 'Você recusou', tone: 'failed', text: 'Nada foi criado.' }
    : { key: 'approve', title: 'Você aprova a proposta', tone: 'future', text: 'Nada é criado antes disso.' }

  const code: TimelineEntry<ProposalTimelineKey> = {
    key: 'code', title: 'O código vem depois', tone: 'future',
    text: 'Escrito por você ou pela IA, e testado nessas situações antes de rodar.',
  }
  return [describe, propose, approve, code]
}
