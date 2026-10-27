import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { ActionCandidateDetail, ActionCandidateSummary, ActionContract, ActionPackageSnapshot, ActionSpecDocument } from 'shared-types'
import { PluginDetail } from './ActionPackagesSection'
import {
  candidateHeadline, candidateSteps, diagnosticLines, failureText, initialChoice, isActionSnapshot, ledStatus, pluginCards, pluginStatus,
} from './actionCandidatesModel'
import { pluginTimeline } from './pluginTimelineModel'

const SHA = 'a'.repeat(64)
const LIMITS = { min_action_interval_ms: 500, max_led_on_ms: 3_660_000, event_timeout_ms: 2000, min_wake_ms: 500, max_wake_ms: 1000 }
const FOCUS_SPEC: ActionSpecDocument = {
  schema_version: 'action-spec/0.1.0',
  identity: { plugin_id: 'focus-light', plugin_version: '0.1.0', title: 'Luz de foco' },
  exposed_actions: [
    { action_id: 'start_focus', label: 'Iniciar foco', params: [{ name: 'minutes', type: 'integer', min: 1, max: 60, default: 25 }] },
    { action_id: 'stop_focus', label: 'Parar', params: [] },
  ],
  state_fields: [{ name: 'active', type: 'boolean' }, { name: 'remaining_s', type: 'integer', min: 0, max: 3600 }],
  limits: LIMITS,
}
const FOCUS: ActionContract = {
  plugin_id: 'focus-light', title: 'Luz de foco', has_reference: true, origin: 'shipped', request: null,
  description: 'Um botão no painel acende o LED enquanto você está em foco.',
  scenario_titles: { 'start-turns-led-on': 'Iniciar acende o LED', 'stop-turns-led-off': 'Parar apaga o LED' },
  spec: FOCUS_SPEC,
}
const MEDIA: ActionContract = {
  plugin_id: 'media-light', title: 'Luz da mídia', has_reference: false, origin: 'shipped', request: null,
  description: 'O LED acende quando você pausa a mídia e apaga quando ela volta a tocar. Não tem botão.',
  scenario_titles: { 'pause-turns-led-on': 'Pausar acende o LED', 'no-media-turns-led-off': 'Sem mídia, o LED apaga' },
  spec: {
    schema_version: 'action-spec/0.2.0',
    identity: { plugin_id: 'media-light', plugin_version: '0.1.0', title: 'Luz da mídia' },
    exposed_actions: [], listens_to: ['media'], state_fields: [{ name: 'paused', type: 'boolean' }], limits: LIMITS,
  },
}

const snapshot = (overrides: Partial<ActionPackageSnapshot> = {}): ActionPackageSnapshot => ({
  status: 'ok', event_seq: 0, trace: [], plugin_id: 'focus-light', plugin_version: '0.1.0',
  package_sha256: '0'.repeat(64), origin: { author: 'human' },
  state: { active: false, remaining_s: 0, blinks_left: 0 }, fault: null, owns_led: true, listens_to: [], actions: [],
  circuit: { kind: 'fake', pin: 'GPIO17', board_pin: 11, led_on: false },
  ...overrides,
})

const candidate = (overrides: Partial<ActionCandidateSummary> = {}): ActionCandidateSummary => ({
  run_id: 'focus-light-20261019-120000-ab12', plugin_id: 'focus-light', author: 'llm', status: 'awaiting-human-review',
  created_at: '2026-10-19T12:00:00+00:00', provider: 'fake:m', model: 'm', attempts: 2,
  tokens_in: 1000, tokens_out: 500, candidate_sha256: SHA,
  conformance: {
    status: 'passed', summary: { total: 2, passed: 2, failed: 0 },
    scenarios: [{ scenario_id: 'start-turns-led-on', status: 'passed' }, { scenario_id: 'stop-turns-led-off', status: 'passed' }],
  },
  provider_error: null, review: null, active: false,
  ...overrides,
})

const detail = (summary: ActionCandidateSummary): ActionCandidateDetail => ({
  ...summary,
  code: 'def create_plugin():\n    return handle_event\n',
  attempt_log: [
    { index: 0, kind: 'creation', model: 'm', tokens_in: 1, tokens_out: 1, latency_ms: 1, source_policy: 'failed', provider_error: null, diagnostic: {} },
    { index: 1, kind: 'repair', model: 'm', tokens_in: 1, tokens_out: 1, latency_ms: 1, source_policy: 'passed', provider_error: null, diagnostic: null },
  ],
})

function card(props: Partial<Parameters<typeof PluginDetail>[0]> = {}) {
  const summary = props.candidate === undefined ? candidate() : props.candidate
  return renderToStaticMarkup(
    <PluginDetail
      contract={FOCUS}
      snapshot={snapshot()}
      candidate={summary}
      detail={summary ? detail(summary) : null}
      busy={false}
      error={null}
      llmOptions={null}
      onGenerate={vi.fn()} onPaste={vi.fn()} onApprove={vi.fn()} onReject={vi.fn()} onRestore={vi.fn()}
      onActivate={vi.fn()} onPlace={vi.fn()}
      {...props}
    />,
  )
}

const titles = (entries: { title: string; tone: string }[]) => entries.map(entry => [entry.title, entry.tone])

describe('the timeline of a plugin', () => {
  it('tells a shipped plugin from where it came to the LED, and offers a new version last', () => {
    expect(titles(pluginTimeline(FOCUS, snapshot(), null))).toEqual([
      ['Plugin do Nexus', 'done'], ['Regras e testes combinados', 'done'], ['Código original do Nexus', 'done'],
      ['Rodando, com o LED', 'done'], ['Versão nova', 'future'],
    ])
  })

  it('starts from the request when the person asked for it, and waits for code', () => {
    const asked = { ...MEDIA, origin: 'proposal' as const, request: 'acender quando eu pausar' }

    expect(titles(pluginTimeline(asked, null, null))).toEqual([
      ['Você pediu', 'done'], ['A IA propôs e você aprovou', 'done'], ['Falta o código', 'current'],
    ])
    expect(pluginTimeline(asked, null, null)[0].text).toBe('“acender quando eu pausar”')
  })

  it('puts a new version after the code that runs, with the decision as the current step', () => {
    const entries = pluginTimeline(FOCUS, snapshot(), candidate())

    expect(titles(entries).slice(-3)).toEqual([
      ['A IA escreveu um código novo', 'done'], ['O Nexus conferiu e testou', 'done'], ['Sua aprovação', 'current'],
    ])
    expect(entries.at(-2)?.text).toBe('Nada proibido. 2 de 2 situações passaram.')
  })

  it('shows what is still ahead while the AI works', () => {
    const entries = pluginTimeline(MEDIA, null, candidate({ status: 'writing', attempts: 2, conformance: null }))

    expect(titles(entries).slice(-4)).toEqual([
      ['A IA está escrevendo', 'working'], ['O Nexus confere e testa', 'future'], ['Sua aprovação', 'future'], ['Rodando', 'future'],
    ])
    expect(entries.at(-4)?.text).toBe('Tentativa 2 de 3…')
  })

  it('ends a failed version with a way to try again', () => {
    const entries = pluginTimeline(MEDIA, null, candidate({ status: 'rejected-checks-failed', candidate_sha256: null, conformance: null }))

    expect(titles(entries).slice(-2)).toEqual([['Não passou na conferência', 'failed'], ['Tentar de novo', 'current']])
  })

  it('says who has the LED when it is not this plugin, and when the host stopped it', () => {
    expect(pluginTimeline(FOCUS, snapshot({ owns_led: false }), null, 'Luz da mídia').at(-2)?.text).toContain('O LED está com Luz da mídia')
    expect(pluginTimeline(FOCUS, snapshot({ fault: 'plugin-timeout' }), null).at(-2)).toMatchObject({ title: 'Parado por segurança', tone: 'failed' })
  })
})

describe('the plugin page', () => {
  it('says how it works in three parts and where the LED is', () => {
    const html = card({ candidate: null, snapshot: snapshot({ circuit: { kind: 'gpio', pin: 'GPIO17', board_pin: 11, led_on: true } }) })

    expect(html).toContain('Como funciona')
    expect(html).toContain('Quando')
    expect(html).toContain('Botão &quot;Iniciar foco&quot;')
    expect(html).toContain('Um botão no painel acende o LED')
    expect(html).toContain('Limites')
    expect(html).toContain('Aceso agora. LED real no pino 11.')
    expect(html).toContain('Linha do tempo')
  })

  it('accepts only well-formed live snapshots', () => {
    expect(isActionSnapshot(snapshot())).toBe(true)
    expect(isActionSnapshot({ plugin_id: 'x' })).toBe(false)
    expect(isActionSnapshot(null)).toBe(false)
    expect(ledStatus(snapshot({ fault: 'plugin-timeout' })).text).toBe('Parado por segurança: o código demorou demais')
  })

  it('names the version state in one line for the list', () => {
    expect(pluginStatus(null, null).text).toBe('Ainda não tem código')
    expect(pluginStatus(snapshot(), candidate({ status: 'writing' })).tone).toBe('working')
    expect(pluginStatus(snapshot(), candidate()).text).toBe('Versão nova esperando sua aprovação')
    expect(pluginStatus(snapshot(), candidate({ status: 'rejected-checks-failed' })).tone).toBe('failed')
  })
})

describe('placing the plugin panel on the device', () => {
  it('always offers the button and shows the last answer', () => {
    const html = card({ candidate: null, placeMessage: 'Pronto: o painel apareceu na tela.' })
    expect(html).toContain('Colocar no painel')
    expect(html).toContain('Pronto: o painel apareceu na tela.')
  })
})

describe('AI-written action package versions', () => {
  it('walks the four steps and waits for the person once the tests pass', () => {
    const steps = candidateSteps(candidate(), detail(candidate()))

    expect(steps.map(step => [step.title, step.tone])).toEqual([
      ['A IA escreve', 'done'], ['Regras do código', 'done'], ['Teste no simulador', 'done'], ['Sua aprovação', 'waiting'],
    ])
    expect(steps[2].status).toBe('2 de 2 situações passaram')
  })

  it('reports progress while the AI is still working', () => {
    expect(candidateSteps(candidate({ status: 'writing', attempts: 2, conformance: null }))[0].status).toBe('Escrevendo… (tentativa 2 de 3)')
    expect(candidateSteps(candidate({ status: 'testing', conformance: null }))[2].tone).toBe('waiting')
  })

  it('never offers approval for a version that failed', () => {
    const exhausted = candidate({ status: 'rejected-budget-exhausted', candidate_sha256: null })

    expect(candidateHeadline(exhausted)).toContain('Nada foi instalado')
    expect(card({ candidate: exhausted })).not.toContain('Aprovar e ativar')
  })

  it('shows the code and both decisions when it is waiting for the person', () => {
    const html = card()

    expect(html).toContain('Aprovar e ativar')
    expect(html).toContain('Recusar')
    expect(html).toContain('A IA não aprova o próprio código')
    expect(html).toMatch(/<details class="pl-more pl-more--code" open="">/)
    expect(html).toContain('def create_plugin()')
    expect(html).toContain('Iniciar acende o LED')
  })

  it('says which code is running and offers the way back to the original one', () => {
    const original = card({ candidate: null })
    const llm = card({
      candidate: null,
      snapshot: snapshot({ origin: { author: 'llm', model: 'm', run_id: 'r', approved_at: '2026-10-19T12:00:00+00:00' } }),
    })
    const pasted = card({
      candidate: null,
      snapshot: snapshot({ origin: { author: 'human', model: null, run_id: 'r', approved_at: '2026-10-19T12:00:00+00:00' } }),
    })

    expect(original).toContain('Código original do Nexus')
    expect(original).not.toContain('Voltar ao código original')
    expect(llm).toContain('Código da IA, aprovado por você')
    expect(llm).toContain('Voltar ao código original')
    expect(pasted).toContain('Seu código, aprovado')
    expect(pasted).toContain('Voltar ao código original')
  })

  it('opens on the last choice, else the chat one, and never on a provider without key', () => {
    const providers = [
      { id: 'gemini', available: false, default_model: 'g-1', models: [{ id: 'g-1' }] },
      { id: 'opencode_go', available: true, default_model: 'd-1', models: [{ id: 'd-1' }, { id: 'd-2' }] },
    ]

    expect(initialChoice(providers, [{ provider: 'opencode_go', model: 'd-2' }, { provider: 'gemini', model: 'g-1' }]))
      .toEqual({ provider: 'opencode_go', model: 'd-2' })
    // O chat está no Gemini sem crédito/chave: cai no primeiro provedor com chave.
    expect(initialChoice(providers, [{ provider: 'gemini', model: 'g-1' }])).toEqual({ provider: 'opencode_go', model: 'd-1' })
    // Modelo que não é daquele provedor volta ao padrão dele.
    expect(initialChoice(providers, [{ provider: 'opencode_go', model: 'g-1' }])).toEqual({ provider: 'opencode_go', model: 'd-1' })
    expect(initialChoice([{ ...providers[0] }], [])).toBeNull()
  })
})

describe('code the person writes', () => {
  const pasted = (overrides: Partial<ActionCandidateSummary> = {}) => candidate({
    run_id: 'media-light-20261026-120000-ab12', plugin_id: 'media-light', author: 'human',
    provider: null, model: null, attempts: 1, tokens_in: 0, tokens_out: 0,
    conformance: {
      status: 'passed', summary: { total: 1, passed: 1, failed: 0 },
      scenarios: [{ scenario_id: 'pause-turns-led-on', status: 'passed' }],
    },
    ...overrides,
  })
  const withDiagnostic = (summary: ActionCandidateSummary, diagnostic: Record<string, unknown>): ActionCandidateDetail => ({
    ...summary,
    code: 'import os\n',
    attempt_log: [{ index: 0, kind: 'pasted', model: null, tokens_in: null, tokens_out: null, latency_ms: null,
      source_policy: 'failed', provider_error: null, diagnostic }],
  })

  it('takes the same four steps, starting with the person instead of the AI', () => {
    const steps = candidateSteps(pasted())

    expect(steps.map(step => [step.title, step.tone])).toEqual([
      ['Você escreve', 'done'], ['Regras do código', 'done'], ['Teste no simulador', 'done'], ['Sua aprovação', 'waiting'],
    ])
    expect(candidateHeadline(pasted())).toContain('Leia mais uma vez')
  })

  it('explains a broken rule in words and never offers approval', () => {
    const failed = pasted({ status: 'rejected-checks-failed', candidate_sha256: null, conformance: null })
    const html = card({
      contract: MEDIA, snapshot: null, candidate: failed,
      detail: withDiagnostic(failed, { source_policy_violations: ['blocked-syntax:Import', 'module-level-execution'] }),
    })

    expect(html).toContain('O que deu errado')
    expect(html).toContain('Usa import, que não é permitido.')
    expect(html).toContain('Tem código solto no topo do arquivo')
    expect(html).not.toContain('Aprovar e ativar')
    expect(candidateSteps(failed)[2].status).toBe('Não chegou aqui')
  })

  it('says which situation failed and what happened before it', () => {
    const failure = {
      scenario_id: 'no-media-turns-led-off', status: 'failed', step: 2, after: ['media paused', 'media none'],
      differences: [{ field: 'led_on', expected: false, actual: true }],
    }
    const crashed = { scenario_id: 'pause-turns-led-on', status: 'failed', after: ['media paused'],
      differences: [{ field: 'fault', expected: null, actual: 'plugin-crashed' }] }

    expect(failureText(failure, MEDIA.scenario_titles)).toBe(
      'Sem mídia, o LED apaga: o LED devia estar apagado, mas ficou aceso. Depois de: media paused → media none.')
    expect(failureText(failure)).toContain('no-media-turns-led-off:')
    expect(failureText(crashed)).toContain('o código travou ao rodar')
    const failed = pasted({ status: 'rejected-checks-failed', candidate_sha256: null })
    expect(diagnosticLines(withDiagnostic(failed, { conformance: { failures: [failure] } }), MEDIA.scenario_titles))
      .toEqual([expect.stringContaining('Sem mídia, o LED apaga')])
  })

  it('offers both ways to a plugin that has no code yet, and nothing that needs running code', () => {
    const html = card({ contract: MEDIA, snapshot: null, candidate: null })

    expect(html).toContain('Falta o código')
    expect(html).toContain('O LED acende quando você pausa a mídia')
    expect(html).toContain('Escrever meu código')
    expect(html).toContain('Pedir à IA para escrever')
    expect(html).not.toContain('Colocar no painel')
    expect(html).not.toContain('Voltar ao código original')
  })
})

describe('one LED, one plugin', () => {
  it('names who has the LED and offers to hand it over', () => {
    const html = card({ candidate: null, snapshot: snapshot({ owns_led: false }), ledOwnerTitle: 'Luz da mídia' })

    expect(html).toContain('Sem o LED: <strong>Luz da mídia</strong> está com ele.')
    expect(html).toContain('Usar o LED aqui')
    expect(card({ candidate: null })).not.toContain('Usar o LED aqui')
  })

  it('warns that approving moves the LED', () => {
    expect(card({ contract: MEDIA, snapshot: null })).toContain('Ao aprovar, o LED passa para este plugin.')
    expect(card()).not.toContain('Ao aprovar, o LED passa')
  })

  it('lists every contract, plus a running plugin the Desktop has no contract for', () => {
    const cards = pluginCards([FOCUS, MEDIA], [snapshot(), snapshot({ plugin_id: 'old-light' })])

    expect(cards.map(item => item.plugin_id)).toEqual(['focus-light', 'media-light', 'old-light'])
  })
})
