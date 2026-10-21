import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { ActionCandidateDetail, ActionCandidateSummary, ActionPackageSnapshot } from 'shared-types'
import { ActionPackageCard } from './ActionPackagesSection'
import { candidateHeadline, candidateSteps, initialChoice } from './actionCandidatesModel'

const SHA = 'a'.repeat(64)

const snapshot = (overrides: Partial<ActionPackageSnapshot> = {}): ActionPackageSnapshot => ({
  status: 'ok', event_seq: 0, trace: [], plugin_id: 'focus-light', plugin_version: '0.1.0',
  package_sha256: '0'.repeat(64), origin: { author: 'human' },
  state: { active: false, remaining_s: 0, blinks_left: 0 }, fault: null, actions: [],
  circuit: { kind: 'fake', pin: 'GPIO17', board_pin: 11, led_on: false },
  ...overrides,
})

const candidate = (overrides: Partial<ActionCandidateSummary> = {}): ActionCandidateSummary => ({
  run_id: 'focus-light-20261019-120000-ab12', plugin_id: 'focus-light', status: 'awaiting-human-review',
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

function card(props: Partial<Parameters<typeof ActionPackageCard>[0]> = {}) {
  const summary = props.candidate === undefined ? candidate() : props.candidate
  return renderToStaticMarkup(
    <ActionPackageCard
      snapshot={snapshot()}
      candidate={summary}
      detail={summary ? detail(summary) : null}
      busy={false}
      error={null}
      llmOptions={null}
      onGenerate={vi.fn()} onApprove={vi.fn()} onReject={vi.fn()} onRestore={vi.fn()} onPlace={vi.fn()}
      {...props}
    />,
  )
}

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
    expect(html).toMatch(/<details class="action-pkg__code" open="">/)
    expect(html).toContain('def create_plugin()')
    expect(html).toContain('Iniciar acende o LED')
  })

  it('says which code is running and offers the way back to the person-written one', () => {
    const human = card({ candidate: null })
    const llm = card({
      candidate: null,
      snapshot: snapshot({ origin: { author: 'llm', model: 'm', run_id: 'r', approved_at: '2026-10-19T12:00:00+00:00' } }),
    })

    expect(human).toContain('código escrito por pessoa')
    expect(human).not.toContain('Voltar ao código da pessoa')
    expect(llm).toContain('código da IA')
    expect(llm).toContain('Voltar ao código da pessoa')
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
