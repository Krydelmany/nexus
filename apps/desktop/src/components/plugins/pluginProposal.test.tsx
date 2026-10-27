import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { ActionProposal, ActionProposalDetail, ActionProposalSummary, ActionSpecDocument } from 'shared-types'
import { PluginCreator } from './PluginCreator'
import { durationText, limitLines, proposalHeadline, proposalSteps, stepSentence, triggerLines } from './pluginProposalModel'
import { proposalTimeline } from './pluginTimelineModel'

const SHA = 'b'.repeat(64)

const SPEC: ActionSpecDocument = {
  schema_version: 'action-spec/0.2.0',
  identity: { plugin_id: 'coffee-light', plugin_version: '0.1.0', title: 'Luz do café' },
  exposed_actions: [{ action_id: 'start_break', label: 'Fui ao café', params: [{ name: 'minutes', type: 'integer', min: 1, max: 30, default: 10 }] }],
  listens_to: ['media'],
  state_fields: [{ name: 'on_break', type: 'boolean' }, { name: 'remaining_s', type: 'integer', min: 0, max: 1800 }],
  limits: { min_action_interval_ms: 500, max_led_on_ms: 1_800_000, event_timeout_ms: 2000, min_wake_ms: 500, max_wake_ms: 1000 },
}

const PROPOSAL: ActionProposal = {
  summary_pt: 'O LED fica aceso enquanto você está no café.',
  plugin_spec: SPEC,
  spec_sha256: 'c'.repeat(64),
  requirement: 'Ao apertar start_break, acenda o LED e conte os minutos.',
  suite: {
    suite_version: 'coffee-light-conformance/1.0.0',
    scenarios: [{
      scenario_id: 'break-turns-led-on',
      steps: [{ press: 'start_break', params: { minutes: 5 } }, { advance_ms: 1000 }, { expect: { led_on: true, state: { on_break: true } } }],
    }],
  },
  scenario_titles: { 'break-turns-led-on': 'Ir ao café acende o LED' },
}

const summary = (overrides: Partial<ActionProposalSummary> = {}): ActionProposalSummary => ({
  proposal_id: 'proposal-20261026-120000-ab12', request: 'luz do café por 10 minutos', status: 'awaiting-human-review',
  created_at: '2026-10-26T12:00:00+00:00', provider: 'fake', model: 'm', attempts: 1, tokens_in: 900, tokens_out: 300,
  proposal_sha256: SHA, plugin_id: 'coffee-light', title: 'Luz do café', summary_pt: PROPOSAL.summary_pt,
  unsupported_reason: null, provider_error: null, review: null,
  ...overrides,
})

const detail = (item: ActionProposalSummary): ActionProposalDetail => ({ ...item, proposal: PROPOSAL, attempt_log: [] })

function creator(props: Partial<Parameters<typeof PluginCreator>[0]> = {}) {
  const proposal = props.proposal === undefined ? summary() : props.proposal
  return renderToStaticMarkup(
    <PluginCreator
      proposal={proposal}
      detail={proposal ? detail(proposal) : null}
      llmOptions={null}
      busy={false}
      onPropose={vi.fn()} onApprove={vi.fn()} onReject={vi.fn()}
      {...props}
    />,
  )
}

describe('a proposal in words', () => {
  it('says each step the way a person would', () => {
    expect(stepSentence({ press: 'start_break', params: { minutes: 5 } }, SPEC)).toBe('Aperta "Fui ao café" (minutes: 5)')
    expect(stepSentence({ signal: 'media', status: 'paused' }, SPEC)).toBe('Quando a mídia pausa')
    expect(stepSentence({ advance_ms: 90_000 }, SPEC)).toBe('Espera 2 min')
    expect(stepSentence({ expect: { led_on: false, idle: true, state: { on_break: false } } }, SPEC))
      .toBe('Confere: LED apagado, on_break = não, nada marcado para depois')
  })

  it('lists what wakes the plugin and the limits the host enforces', () => {
    expect(triggerLines(SPEC)).toEqual([
      'Botão "Fui ao café" com minutes de 1 a 30 (começa em 10)',
      'Avisos da mídia: tocando, pausada ou sem mídia',
    ])
    expect(limitLines(SPEC)[0]).toContain('no máximo 30 min seguidos')
    expect(limitLines(SPEC).at(-1)).toContain('nunca pisca mais de 3 vezes por segundo')
    expect(durationText(500)).toBe('500 ms')
    expect(durationText(1500)).toBe('1,5 s')
    expect(durationText(14_400_000)).toBe('4 h')
  })

  it('walks three steps and waits for the person', () => {
    expect(proposalSteps(summary()).map(step => [step.title, step.tone])).toEqual([
      ['A IA propõe', 'done'], ['O Nexus confere', 'done'], ['Sua aprovação', 'waiting'],
    ])
    expect(proposalSteps(summary({ status: 'writing', attempts: 2 }))[0].status).toBe('Pensando… (tentativa 2 de 3)')
    expect(proposalSteps(summary({ status: 'unsupported' }))[0].tone).toBe('warning')
    expect(proposalHeadline(summary({ status: 'rejected-budget-exhausted' }))).toContain('Nada foi criado')
  })
})

describe('creating a plugin on the Plugins screen', () => {
  it('starts with the box, examples and the chat shortcut', () => {
    const html = creator({ proposal: null })

    expect(html).toContain('Criar um plugin novo')
    expect(html).toContain('O que o LED deve fazer?')
    expect(html).toContain('Piscar o LED 3 vezes quando eu apertar um botão')
    expect(html).toContain('<code>/plugin</code>')
    expect(html).not.toContain('Aprovar a proposta')
  })

  it('arrives filled in from the chat', () => {
    const html = creator({ proposal: null, incoming: { text: 'acender o LED quando eu pausar', nonce: 1 } })

    expect(html).toMatch(/<textarea[^>]*>acender o LED quando eu pausar<\/textarea>/)
  })

  it('shows the scenarios in words and both decisions before anything exists', () => {
    const html = creator()

    expect(html).toContain('Ir ao café acende o LED')
    expect(html).toContain('Aperta &quot;Fui ao café&quot; (minutes: 5)')
    expect(html).toContain('Situações que o código vai ter que cumprir (1)')
    expect(html).toContain('A IA não aprova a própria proposta')
    expect(html).toContain('Aprovar a proposta')
    expect(html).toContain('Recusar')
  })

  it('explains a request the Nexus cannot do, with no decision to make', () => {
    const html = creator({ proposal: summary({ status: 'unsupported', unsupported_reason: 'O Nexus não toca sons.', proposal_sha256: null }) })

    expect(html).toContain('O Nexus não toca sons.')
    expect(html).not.toContain('Aprovar a proposta')
  })

  it('starts over once a proposal was decided', () => {
    const html = creator({ proposal: summary({ status: 'approved' }) })

    expect(html).toContain('Diga o que o LED deve fazer')
    expect(html).not.toContain('Aprovar a proposta')
  })

  it('walks the request as a timeline, with what comes next in grey', () => {
    expect(proposalTimeline(null).map(entry => [entry.title, entry.tone])).toEqual([
      ['Diga o que o LED deve fazer', 'current'], ['A IA propõe como ele funciona', 'future'],
      ['Você aprova a proposta', 'future'], ['O código vem depois', 'future'],
    ])
    expect(proposalTimeline(summary()).map(entry => entry.tone)).toEqual(['done', 'done', 'current', 'future'])
    expect(proposalTimeline(summary({ status: 'unsupported', unsupported_reason: 'Sem som.' }))[1])
      .toMatchObject({ tone: 'warning', text: 'Sem som.' })
  })
})
