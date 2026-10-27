import { useEffect, useRef, useState } from 'react'
import type { ActionProposal, ActionProposalDetail, ActionProposalSummary, ActionScenarioStep } from 'shared-types'
import { Notice } from '../shared/Notice'
import type { LlmChoice, LlmOptions } from './actionCandidatesApi'
import { initialChoice, shortSha } from './actionCandidatesModel'
import { HowItWorks } from './HowItWorks'
import { LlmChoicePicker } from './LlmChoicePicker'
import { REQUEST_EXAMPLES, isProposalInProgress, proposalIssueLines, stepSentence } from './pluginProposalModel'
import { proposalTimeline } from './pluginTimelineModel'
import { Timeline } from './Timeline'

/*
 * "Novo plugin": a pessoa escreve o que o LED deve fazer, a IA propõe como ele
 * funciona e as situações de teste, e a pessoa aprova. A tela é a própria linha
 * do tempo desse caminho: as etapas futuras aparecem em cinza, explicando o que
 * vem depois. Também se chega aqui pelo /plugin do chat, que só preenche o
 * pedido: nada é enviado à IA sem o clique.
 */

/** Pedido que chegou pelo /plugin do chat; o nonce muda a cada envio, mesmo com o mesmo texto. */
export interface PluginRequest {
  text: string
  nonce: number
}

const MIN_REQUEST = 5
const MAX_REQUEST = 500

export interface PluginCreatorProps {
  proposal: ActionProposalSummary | null
  detail: ActionProposalDetail | null
  llmOptions: LlmOptions | null
  preferredChoice?: LlmChoice | null
  busy: boolean
  /** O último pedido desta caixa que o Nexus Core recusou. */
  error?: string | null
  incoming?: PluginRequest | null
  onPropose: (request: string, choice: LlmChoice) => void
  onApprove: (proposalId: string, sha256: string) => void
  onReject: (proposalId: string) => void
}

const stepKind = (step: ActionScenarioStep) =>
  'press' in step ? 'press' : 'signal' in step ? 'signal' : 'advance_ms' in step ? 'wait' : 'check'

/** A proposta como a pessoa lê: como ele funciona e as situações que o código vai ter que cumprir. */
export function ProposalReview({ proposal }: { proposal: ActionProposal }) {
  const spec = proposal.plugin_spec
  const scenarios = proposal.suite.scenarios
  return (
    <div className="pl-proposal">
      <div className="pl-proposal__title">
        <strong>{spec.identity.title}</strong>
      </div>
      <HowItWorks spec={spec} summary={proposal.summary_pt} />
      <div>
        <h4 className="pl-proposal__heading">Situações que o código vai ter que cumprir ({scenarios.length})</h4>
        <ol className="pl-scenarios">
          {scenarios.map(scenario => (
            <li key={scenario.scenario_id}>
              <strong>{proposal.scenario_titles[scenario.scenario_id] ?? scenario.scenario_id}</strong>
              <ol className="pl-scenarios__steps">
                {scenario.steps.map((step, stepIndex) => (
                  <li key={stepIndex} data-kind={stepKind(step)}>{stepSentence(step, spec)}</li>
                ))}
              </ol>
            </li>
          ))}
        </ol>
      </div>
      <details className="pl-more">
        <summary>Ler o texto que a IA programadora vai receber</summary>
        <pre className="pl-code"><code>{proposal.requirement}</code></pre>
      </details>
    </div>
  )
}

export function PluginCreator({
  proposal, detail, llmOptions, preferredChoice, busy, error, incoming, onPropose, onApprove, onReject,
}: PluginCreatorProps) {
  const [request, setRequest] = useState(incoming?.text ?? '')
  const [seenNonce, setSeenNonce] = useState(incoming?.nonce ?? null)
  const [picking, setPicking] = useState(false)
  const [picked, setPicked] = useState<LlmChoice | null>(null)
  // Pedido que não deu certo: a pessoa volta ao começo e pede outra coisa.
  const [dismissed, setDismissed] = useState<string | null>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  // Um /plugin novo do chat troca o texto, mesmo que a tela já estivesse aberta.
  if (incoming && incoming.nonce !== seenNonce) {
    setSeenNonce(incoming.nonce)
    setRequest(incoming.text)
  }
  useEffect(() => {
    if (incoming) inputRef.current?.focus()
  }, [incoming])

  const choice = picked ?? (llmOptions
    ? initialChoice(llmOptions.providers, [preferredChoice, llmOptions.default].filter((item): item is LlmChoice => !!item))
    : null)
  const provider = llmOptions?.providers.find(item => item.id === choice?.provider)
  const modelLabel = provider?.models.find(item => item.id === choice?.model)?.label ?? choice?.model
  // Uma proposta já decidida não prende a tela: "Novo plugin" volta a ser só o pedido.
  const visible = proposal && proposal.proposal_id !== dismissed
    && proposal.status !== 'approved' && proposal.status !== 'rejected-by-human' ? proposal : null
  const running = isProposalInProgress(visible)
  const current = detail && visible && detail.proposal_id === visible.proposal_id ? detail : null
  const content = current?.proposal ?? null
  const awaiting = visible?.status === 'awaiting-human-review' && !!visible.proposal_sha256
  const issues = visible?.status === 'rejected-budget-exhausted' ? proposalIssueLines(current) : []
  const trimmed = request.trim()
  const canAsk = trimmed.length >= MIN_REQUEST && !!choice && !busy

  const ask = () => { if (canAsk && choice) onPropose(trimmed, choice) }
  const startOver = () => {
    if (!visible) return
    setRequest(visible.request)
    setDismissed(visible.proposal_id)
  }

  const describe = (
    <div className="pl-ask">
      <div className="pl-ask__box">
        <label className="nx-visually-hidden" htmlFor="plugin-request">O que o LED deve fazer?</label>
        <textarea
          id="plugin-request"
          ref={inputRef}
          className="pl-ask__input"
          rows={2}
          maxLength={MAX_REQUEST}
          value={request}
          onChange={event => setRequest(event.target.value)}
          onKeyDown={event => {
            if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); ask() }
          }}
          placeholder="Ex.: acender o LED quando eu pausar a mídia"
        />
        <div className="pl-ask__bar">
          <button type="button" className="pl-ask__model" aria-expanded={picking} onClick={() => setPicking(open => !open)} title="Trocar a IA">
            {choice ? <>{provider?.label ?? choice.provider}: {modelLabel}</> : 'Escolher a IA'}
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M6 9l6 6 6-6" />
            </svg>
          </button>
          <button type="button" className="nx-btn nx-btn--primary" disabled={!canAsk} onClick={ask}>
            Pedir a proposta
          </button>
        </div>
      </div>
      {picking && <LlmChoicePicker llmOptions={llmOptions} choice={choice} onPick={setPicked} />}
      {!trimmed && (
        <div className="pl-ask__examples" role="group" aria-label="Exemplos de pedido">
          {REQUEST_EXAMPLES.map(example => (
            <button key={example} type="button" className="pl-chip" onClick={() => { setRequest(example); inputRef.current?.focus() }}>
              {example}
            </button>
          ))}
        </div>
      )}
      <p className="pl-hint">
        Chama a IA de verdade, com um custo pequeno. Atalho: no chat do Assistente, <code>/plugin</code> e o pedido trazem você para cá.
      </p>
      {error && <Notice kind="error" compact className="pl-notice">{error}</Notice>}
    </div>
  )

  return (
    <section className="pl-new" aria-label="Criar um plugin novo" data-running={running || undefined}>
      <Timeline
        entries={proposalTimeline(visible)}
        label="Caminho do plugin novo"
        render={entry => {
          if (entry.key === 'describe') return visible ? null : describe
          if (entry.key === 'propose' && visible) {
            if (['unsupported', 'rejected-budget-exhausted', 'aborted-provider-error'].includes(visible.status)) {
              return <>
                {visible.provider_error && <p className="pl-meta">Motivo: <code>{visible.provider_error}</code></p>}
                {issues.length > 0 && (
                  <details className="pl-more">
                    <summary>Ver o que o Nexus recusou na última tentativa</summary>
                    <ul>{issues.map(line => <li key={line}>{line}</li>)}</ul>
                  </details>
                )}
                <button type="button" className="nx-btn" onClick={startOver}>Pedir outra coisa</button>
              </>
            }
            if (awaiting && content) return <ProposalReview proposal={content} />
          }
          if (entry.key === 'approve' && awaiting && visible?.proposal_sha256) {
            const sha = visible.proposal_sha256
            return <>
              <div className="pl-decision">
                <span>Aprovando, o plugin entra na lista, ainda sem código; depois você escolhe entre escrever o código ou pedir à IA.</span>
                <div className="pl-actions">
                  <button type="button" className="nx-btn nx-btn--danger" onClick={() => onReject(visible.proposal_id)} disabled={busy}>
                    Recusar
                  </button>
                  <button type="button" className="nx-btn nx-btn--primary" onClick={() => onApprove(visible.proposal_id, sha)} disabled={busy}>
                    Aprovar a proposta
                  </button>
                </div>
              </div>
              <p className="pl-meta">
                {visible.model && <>Modelo <code>{visible.model}</code>. </>}
                {visible.tokens_in + visible.tokens_out > 0 && <>{(visible.tokens_in + visible.tokens_out).toLocaleString('pt-BR')} tokens. </>}
                Impressão digital <code title={sha}>{shortSha(sha)}</code>
              </p>
            </>
          }
          return null
        }}
      />
    </section>
  )
}
