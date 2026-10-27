import type { ActionCandidateDetail, ActionCandidateSummary, ActionContract, ActionPackageSnapshot, ActionSpecDocument } from 'shared-types'
import type { StepTone } from './pluginsModel'

/*
 * Versões novas de um plugin de LED. A jornada tem 4 etapas, na ordem em que
 * acontecem: alguém escreve (a IA ou a própria pessoa, colando o código), o host
 * confere as regras do código, o host testa no simulador e, por fim, uma pessoa
 * decide. O código colado passa pelas mesmas etapas que o da IA.
 */

export const MAX_ATTEMPTS = 3

export type CandidateStepKey = 'write' | 'rules' | 'test' | 'decision'

export interface CandidateStep {
  key: CandidateStepKey
  title: string
  tone: StepTone
  status: string
}

/** O que chega ao código e o que ele devolve, tirado da ficha, para quem vai escrever à mão. */
export function contractHints(spec: ActionSpecDocument | null): string[] {
  if (!spec) return []
  const events = [
    ...spec.exposed_actions.map(action => JSON.stringify({
      type: 'action',
      action_id: action.action_id,
      params: Object.fromEntries(action.params.map(param => [param.name, param.default])),
    })),
    ...(spec.listens_to ?? []).map(source => source === 'media'
      ? '{"type": "media", "status": "paused"} (ou "playing", "none")'
      : JSON.stringify({ type: source, status: '...' })),
    '{"type": "wake", "elapsed_ms": 1000} (só se o código pedir para ser acordado)',
  ]
  const state = spec.state_fields.map(field => field.type === 'integer'
    ? `"${field.name}": ${field.min} a ${field.max}`
    : `"${field.name}": True/False`)
  return [`Eventos: ${events.join('; ')}.`, `Estado: {${state.join(', ')}}.`]
}

export const PASTE_RULES = [
  'No topo do arquivo, só def e class: nada de import nem de código solto.',
  'Sem funções prontas do Python (len, print, int, range…) e sem nomes que começam com _.',
  'O LED só muda por client.call("actuator:led", "set", {"on": True}).',
  'Devolva {"status": "ok", "state": {...}, "wake_after_ms": None}.',
]

export const PASTE_PLACEHOLDER = [
  'def handle_event(client, event, state):',
  '    ...',
  '    return {"status": "ok", "state": state, "wake_after_ms": None}',
  '',
  '',
  'def create_plugin():',
  '    return handle_event',
  '',
].join('\n')

const SYNTAX_TEXT: Record<string, string> = {
  Import: 'import', ImportFrom: 'import', Lambda: 'lambda', With: 'with', Global: 'global',
  Nonlocal: 'nonlocal', Yield: 'yield', YieldFrom: 'yield', AsyncFunctionDef: 'async',
  AsyncFor: 'async', AsyncWith: 'async', Await: 'await',
}

const RULE_TEXT: Record<string, string> = {
  'invalid-utf8': 'O texto não está em UTF-8.',
  'too-many-lines': 'Passou de 300 linhas.',
  'invalid-python': 'Não é Python válido (erro de sintaxe).',
  'too-many-ast-nodes': 'O código é grande demais.',
  'ast-too-deep': 'O código tem blocos dentro de blocos demais.',
  'module-level-execution': 'Tem código solto no topo do arquivo; lá só pode def e class.',
  'blocked-name': 'Usa um nome proibido (como open, eval ou getattr) ou que começa com _.',
  'blocked-attribute': 'Usa um atributo que começa com _ ou format.',
  'blocked-function-name': 'Tem função com nome que começa com _.',
  'function-decoration-or-default': 'Usa decorador ou valor padrão em argumento.',
  'function-annotation': 'Usa anotação de tipo.',
  'class-inheritance-or-decoration': 'Tem classe com herança ou decorador.',
  'class-level-execution': 'Tem código solto dentro de uma classe.',
  'compile-failed': 'O Python não conseguiu compilar o código.',
}

export function ruleText(code: string): string {
  if (code.startsWith('blocked-syntax:')) {
    const node = code.slice('blocked-syntax:'.length)
    return `Usa ${SYNTAX_TEXT[node] ?? node}, que não é permitido.`
  }
  return RULE_TEXT[code] ?? code
}

const FAULT_TEXT: Record<string, string> = {
  'plugin-crashed': 'o código travou ao rodar (uma função proibida, como len ou print, trava)',
  'plugin-timeout': 'o código demorou demais',
  'invalid-state': 'devolveu um estado fora do combinado',
  'invalid-result': 'respondeu num formato errado',
  'plugin-reported-error': 'o próprio código avisou erro',
  'capability-denied': 'pediu algo que não tem permissão',
  'invalid-arguments': 'usou o LED de um jeito não permitido',
  'too-many-requests': 'mexeu no LED vezes demais num só evento',
  'led-flashing-too-fast': 'piscou o LED mais de 3 vezes por segundo',
  'led-on-too-long': 'deixou o LED aceso tempo demais',
  'protocol-violation': 'quebrou o protocolo com o Nexus',
  'output-limit': 'mandou dados demais',
}

export function faultText(code: string): string {
  return FAULT_TEXT[code] ?? code
}

const record = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)

/** O que chega pelo socket: só aceita o formato que a tela usa. */
export function isActionSnapshot(value: unknown): value is ActionPackageSnapshot {
  return record(value) && typeof value.plugin_id === 'string' && record(value.circuit) && record(value.origin)
}

export type LedTone = 'lit' | 'dark' | 'fault' | 'unknown'

/** Como o LED está agora, pelo que o host escreveu no pino (nunca pelo que o plugin diz). */
export function ledStatus(snapshot: ActionPackageSnapshot): { tone: LedTone; text: string } {
  if (snapshot.fault) return { tone: 'fault', text: `Parado por segurança: ${faultText(snapshot.fault)}` }
  const on = snapshot.circuit.led_on
  if (on === true) return { tone: 'lit', text: 'Aceso agora' }
  if (on === false) return { tone: 'dark', text: 'Apagado agora' }
  return { tone: 'unknown', text: 'Sem confirmação do LED' }
}

export function circuitText(snapshot: ActionPackageSnapshot): string {
  const { kind, board_pin: pin } = snapshot.circuit
  return kind === 'gpio' ? `LED real no pino ${pin}` : 'LED simulado: nenhum LED ligado ao Core'
}

/** O que faz o plugin agir, numa frase curta. */
export function triggerText(spec: ActionSpecDocument | null): string | null {
  if (!spec) return null
  const parts = [
    ...(spec.exposed_actions.length ? ['aos botões do painel'] : []),
    ...(spec.listens_to ?? []).map(source => source === 'media' ? 'à mídia do PC' : `a ${source}`),
  ]
  return parts.length ? `Reage ${parts.join(' e ')}` : null
}

export type PluginTone = 'attention' | 'working' | 'failed' | 'idle'

/** A linha do cartão fechado: o que importa saber sobre o plugin sem abri-lo. */
export function pluginStatus(snapshot: ActionPackageSnapshot | null, candidate: ActionCandidateSummary | null): { tone: PluginTone; text: string } {
  if (candidate && IN_PROGRESS.has(candidate.status)) {
    return { tone: 'working', text: candidate.author === 'llm' ? 'A IA está escrevendo uma versão nova…' : 'Conferindo o seu código…' }
  }
  if (candidate?.status === 'awaiting-human-review') return { tone: 'attention', text: 'Versão nova esperando sua aprovação' }
  if (candidate && FAILED.has(candidate.status)) return { tone: 'failed', text: 'A última versão não passou' }
  if (!snapshot) return { tone: 'idle', text: 'Ainda não tem código' }
  const { origin } = snapshot
  if (origin.author === 'llm') return { tone: 'idle', text: 'Código da IA, aprovado por você' }
  if (origin.run_id) return { tone: 'idle', text: 'Código que você escreveu' }
  return { tone: 'idle', text: 'Código original do Nexus' }
}

const FAILED = new Set(['rejected-budget-exhausted', 'rejected-checks-failed', 'aborted-provider-error', 'aborted-host-error'])

/** Versões já decididas não precisam de destaque: viram uma linha com o registro. */
export function isSettled(candidate: ActionCandidateSummary): boolean {
  return candidate.status === 'approved' || candidate.status === 'rejected-by-human'
}

const ledWord = (value: unknown) => value === true ? 'aceso' : value === false ? 'apagado' : 'sem confirmação'

function differenceText(item: Record<string, unknown>): string {
  const { field, expected, actual } = item
  if (field === 'led_on') return `o LED devia estar ${ledWord(expected)}, mas ficou ${ledWord(actual)}`
  if (field === 'fault') return `o Nexus parou o plugin: ${FAULT_TEXT[String(actual)] ?? String(actual)}`
  if (field === 'idle') return expected ? 'pediu para ser acordado sem precisar' : 'não pediu para ser acordado'
  return `${String(field)} devia ser ${JSON.stringify(expected)}, veio ${JSON.stringify(actual)}`
}

/** Uma situação que falhou, em português, com o que aconteceu antes. */
export function failureText(failure: unknown, titles: Record<string, string> = {}): string | null {
  if (!record(failure) || typeof failure.scenario_id !== 'string') return null
  const label = scenarioText(failure.scenario_id, titles)
  const differences = Array.isArray(failure.differences) ? failure.differences.filter(record) : []
  if (differences.length === 0) return `${label}: o teste não chegou ao fim (${String(failure.code ?? 'erro')}).`
  const after = Array.isArray(failure.after) && failure.after.length > 0
    ? ` Depois de: ${failure.after.map(String).join(' → ')}.`
    : ''
  return `${label}: ${differences.map(differenceText).join('; ')}.${after}`
}

/** O que deu errado na última tentativa: regras quebradas ou situações que falharam. */
export function diagnosticLines(detail: ActionCandidateDetail | null | undefined, titles: Record<string, string> = {}): string[] {
  const diagnostic = detail?.attempt_log.at(-1)?.diagnostic
  if (!record(diagnostic)) return []
  if (Array.isArray(diagnostic.source_policy_violations)) {
    return diagnostic.source_policy_violations.map(code => ruleText(String(code)))
  }
  const conformance = diagnostic.conformance
  if (record(conformance) && Array.isArray(conformance.failures)) {
    return conformance.failures.map(item => failureText(item, titles)).filter((line): line is string => line !== null)
  }
  if (diagnostic.static_check === 'no-python-block') return ['A resposta não trouxe um bloco de código Python.']
  return []
}

/** O nome em português que o contrato dá à situação; sem nome, o identificador. */
export function scenarioText(id: string, titles: Record<string, string> = {}): string {
  return titles[id] ?? id
}

export const IN_PROGRESS = new Set(['writing', 'checking', 'testing'])

export function isInProgress(candidate: ActionCandidateSummary | null | undefined): boolean {
  return !!candidate && IN_PROGRESS.has(candidate.status)
}

/** Um cartão por contrato; um plugin rodando sem contrato conhecido também aparece. */
export function pluginCards(contracts: ActionContract[], packages: ActionPackageSnapshot[]): ActionContract[] {
  const known = new Set(contracts.map(item => item.plugin_id))
  const extra = packages
    .filter(item => !known.has(item.plugin_id))
    .map((item): ActionContract => ({
      plugin_id: item.plugin_id, title: item.plugin_id, has_reference: !item.origin.run_id, origin: 'shipped',
      request: null, description: null, scenario_titles: {}, spec: null,
    }))
  return [...contracts, ...extra]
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

  const write: CandidateStep = candidate.author === 'human'
    ? { key: 'write', title: 'Você escreve', tone: 'done', status: 'Código colado por você' }
    : status === 'aborted-provider-error'
    ? { key: 'write', title: 'A IA escreve', tone: 'failed', status: 'A IA não respondeu' }
    : status === 'writing'
      ? { key: 'write', title: 'A IA escreve', tone: 'waiting', status: `Escrevendo… (tentativa ${Math.max(1, candidate.attempts)} de ${MAX_ATTEMPTS})` }
      : { key: 'write', title: 'A IA escreve', tone: 'done', status: `Escrito em ${attemptsText(candidate.attempts)}` }

  const rules: CandidateStep = status === 'checking'
    ? { key: 'rules', title: 'Regras do código', tone: 'waiting', status: 'Conferindo…' }
    : status === 'writing' || status === 'aborted-provider-error' || status === 'aborted-host-error'
      ? { key: 'rules', title: 'Regras do código', tone: 'unknown', status: finished ? 'Não chegou aqui' : 'Ainda não' }
      : lastPolicy !== 'failed' && (candidate.conformance || lastPolicy === 'passed')
        ? { key: 'rules', title: 'Regras do código', tone: 'done', status: 'Nada proibido' }
        : { key: 'rules', title: 'Regras do código', tone: 'failed', status: 'Usou algo proibido' }

  const conformance = candidate.conformance
  const test: CandidateStep = status === 'testing'
    ? { key: 'test', title: 'Teste no simulador', tone: 'waiting', status: 'Testando…' }
    : !conformance
      ? { key: 'test', title: 'Teste no simulador', tone: 'unknown', status: finished ? 'Não chegou aqui' : 'Ainda não' }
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
    case 'awaiting-human-review': return candidate.author === 'human'
      ? 'O código passou nos testes. Leia mais uma vez e decida.'
      : 'O código passou nos testes. Agora é com você: leia e decida.'
    case 'approved': return candidate.active ? 'Você aprovou. Este é o código que está rodando.' : 'Você aprovou esta versão, mas outra está rodando agora.'
    case 'rejected-by-human': return 'Você recusou esta versão. Ela nunca rodou fora do teste.'
    case 'rejected-budget-exhausted': return `A IA não acertou em ${MAX_ATTEMPTS} tentativas. Nada foi instalado.`
    case 'rejected-checks-failed': return 'O código não passou nas conferências. Nada foi instalado: corrija e cole de novo.'
    case 'aborted-provider-error': return 'Não foi possível falar com a IA. Nada foi instalado.'
    case 'aborted-host-error': return 'O Nexus não conseguiu conferir o código. Nada foi instalado.'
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

/** Espaços ou tabs, e quantos, pela primeira linha indentada. */
export function indentationText(code: string): string {
  const first = code.split('\n').find(line => /^[ \t]+\S/.test(line))
  if (!first) return 'Sem indentação'
  if (first.startsWith('\t')) return 'Tabs'
  return `Espaços: ${first.length - first.trimStart().length}`
}
