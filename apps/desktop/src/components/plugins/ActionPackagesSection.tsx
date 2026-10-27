import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import type {
  ActionCandidateDetail,
  ActionCandidateSummary,
  ActionContract,
  ActionPackageSnapshot,
  ActionProposalDetail,
  ActionProposalSummary,
} from 'shared-types'
import { ACTION_PACKAGE_EVENT } from '../../hooks/actionPackageEvents'
import { Notice } from '../shared/Notice'
import {
  activatePlugin,
  approveCandidate,
  approveProposal,
  placeActionWidget,
  rejectCandidate,
  rejectProposal,
  requestActionPackages,
  requestCandidateDetail,
  requestCandidates,
  requestLlmOptions,
  requestProposalDetail,
  requestProposals,
  restoreReferenceCode,
  startGeneration,
  startProposal,
  submitPastedCode,
  type LlmChoice,
  type LlmOptions,
} from './actionCandidatesApi'
import {
  circuitText,
  contractHints,
  diagnosticLines,
  initialChoice,
  isActionSnapshot,
  isInProgress,
  latestCandidate,
  ledStatus,
  PASTE_PLACEHOLDER,
  PASTE_RULES,
  pluginCards,
  pluginStatus,
  scenarioText,
  shortSha,
} from './actionCandidatesModel'
import { CodeViewer } from './CodeViewer'
import { HowItWorks } from './HowItWorks'
import { LedGlyph } from './LedGlyph'
import { LlmChoicePicker } from './LlmChoicePicker'
import { PluginCreator, type PluginRequest } from './PluginCreator'
import { isProposalInProgress, latestProposal } from './pluginProposalModel'
import { pluginTimeline, type PluginTimelineKey, type TimelineEntry } from './pluginTimelineModel'
import { Timeline } from './Timeline'

/*
 * Plugins do LED em três lugares, cada um com uma pergunta:
 * - a lista ("o que eu tenho e quem está com o LED?");
 * - a página do plugin ("como ele funciona e por onde ele passou?"), com a
 *   linha do tempo do pedido até o LED, e a decisão no ponto em que ela cabe;
 * - "Novo plugin" ("como peço um?"), que é a linha do tempo do pedido.
 * Nada roda fora do teste antes de uma pessoa aprovar, e há um LED só: um plugin
 * manda nele por vez.
 */

const POLL_MS = 1500
const CHOICE_KEY = 'nexus.actionGeneration.choice'

// Conveniência por navegador: lembra o último provedor/modelo usado aqui.
function savedChoice(): LlmChoice | null {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(CHOICE_KEY) ?? 'null')
    if (value && typeof value === 'object' && 'provider' in value && 'model' in value
      && typeof value.provider === 'string' && typeof value.model === 'string') {
      return { provider: value.provider, model: value.model }
    }
  } catch { /* sem armazenamento: usa o padrão do chat */ }
  return null
}

function saveChoice(choice: LlmChoice) {
  try { window.localStorage.setItem(CHOICE_KEY, JSON.stringify(choice)) } catch { /* opcional */ }
}

function BackLink({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="pl-back" onClick={onClick}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M15 6l-6 6 6 6" />
      </svg>
      Seus plugins
    </button>
  )
}

/** A frase do topo da página: o LED, dito do ponto de vista deste plugin. */
function ledLine(snapshot: ActionPackageSnapshot | null, ledOwnerTitle: string | null): ReactNode {
  if (!snapshot) return 'Ainda não tem código: ele não roda.'
  if (snapshot.owns_led) return <>{ledStatus(snapshot).text}. {circuitText(snapshot)}.</>
  return <>Sem o LED: <strong>{ledOwnerTitle ?? 'outro plugin'}</strong> está com ele.</>
}

function VersionMeta({ candidate }: { candidate: ActionCandidateSummary }) {
  return (
    <p className="pl-meta">
      {candidate.model && <>Modelo <code>{candidate.model}</code>. </>}
      {candidate.tokens_in + candidate.tokens_out > 0 && <>{(candidate.tokens_in + candidate.tokens_out).toLocaleString('pt-BR')} tokens. </>}
      Impressão digital <code title={candidate.candidate_sha256 ?? undefined}>{shortSha(candidate.candidate_sha256)}</code>
    </p>
  )
}

export interface PluginDetailProps {
  contract: ActionContract
  /** null enquanto nenhuma versão foi aprovada (plugin sem código original). */
  snapshot: ActionPackageSnapshot | null
  /** Nome do plugin que está com o LED, quando não é este. */
  ledOwnerTitle?: string | null
  candidate: ActionCandidateSummary | null
  detail: ActionCandidateDetail | null
  busy: boolean
  error: string | null
  llmOptions: LlmOptions | null
  /** Escolha que a tela abre selecionada (última usada aqui, senão a do chat). */
  preferredChoice?: LlmChoice | null
  onGenerate: (choice: LlmChoice) => void
  onPaste: (code: string) => void
  onApprove: (runId: string, sha256: string) => void
  onReject: (runId: string) => void
  onRestore: () => void
  onActivate: () => void
  onPlace: () => void
  /** Resposta do último "Colocar no painel". */
  placeMessage?: string | null
}

/** A página de um plugin: como ele funciona e a linha do tempo, do pedido até o LED. */
export function PluginDetail({
  contract, snapshot, ledOwnerTitle = null, candidate, detail, busy, error, llmOptions, preferredChoice, onGenerate,
  onPaste, onApprove, onReject, onRestore, onActivate, onPlace, placeMessage,
}: PluginDetailProps) {
  const id = contract.plugin_id
  const [form, setForm] = useState<'ai' | 'paste' | null>(null)
  const [picked, setPicked] = useState<LlmChoice | null>(null)
  const [draft, setDraft] = useState('')
  const choice = picked ?? (llmOptions
    ? initialChoice(llmOptions.providers, [preferredChoice, llmOptions.default].filter((item): item is LlmChoice => !!item))
    : null)
  const titles = contract.scenario_titles
  const running = isInProgress(candidate)
  const awaiting = candidate?.status === 'awaiting-human-review' && !!candidate.candidate_sha256
  const candidateDetail = detail?.run_id === candidate?.run_id ? detail : null
  const code = candidateDetail?.code ?? null
  const ownsLed = snapshot?.owns_led === true
  const failed = candidate?.status === 'rejected-checks-failed' || candidate?.status === 'rejected-budget-exhausted'
  const problems = failed ? diagnosticLines(candidateDetail, titles) : []
  const led = ownsLed && snapshot ? ledStatus(snapshot) : null

  // Quem corrige o próprio código recomeça do que colou, não de uma caixa vazia.
  const openPaste = () => {
    if (!draft && candidate?.author === 'human' && code) setDraft(code)
    setForm('paste')
  }

  const writeCode = form === 'paste' ? (
    <div className="pl-form" role="group" aria-label="Escrever o código do plugin">
      <p>Cole ou escreva o código Python. O Nexus confere as regras e testa num LED simulado, como faz com o código da IA.</p>
      <details className="pl-more">
        <summary>Regras do código</summary>
        <ul>{[...contractHints(contract.spec), ...PASTE_RULES].map(rule => <li key={rule}>{rule}</li>)}</ul>
      </details>
      <textarea
        className="pl-editor"
        aria-label="Código do plugin"
        value={draft}
        onChange={event => setDraft(event.target.value)}
        placeholder={PASTE_PLACEHOLDER}
        spellCheck={false}
        rows={14}
        maxLength={64_000}
      />
      <div className="pl-actions pl-actions--end">
        <button type="button" className="nx-btn" onClick={() => setForm(null)}>Cancelar</button>
        <button type="button" className="nx-btn nx-btn--primary" disabled={!draft.trim()} onClick={() => { setForm(null); onPaste(draft) }}>
          Conferir o código
        </button>
      </div>
    </div>
  ) : form === 'ai' ? (
    <div className="pl-form" role="group" aria-label="Confirmar pedido à IA">
      <p>Escolha qual IA vai escrever. Isso chama a IA de verdade e tem um custo pequeno. O código só roda depois que você aprovar.</p>
      <LlmChoicePicker llmOptions={llmOptions} choice={choice} onPick={setPicked} />
      <div className="pl-actions pl-actions--end">
        <button type="button" className="nx-btn" onClick={() => setForm(null)}>Cancelar</button>
        <button type="button" className="nx-btn nx-btn--primary" disabled={!choice} onClick={() => { if (choice) { setForm(null); onGenerate(choice) } }}>
          Sim, pedir
        </button>
      </div>
    </div>
  ) : (
    <div className="pl-actions">
      <button type="button" className={`nx-btn ${snapshot ? 'nx-btn--soft' : 'nx-btn--primary'}`} onClick={() => setForm('ai')} disabled={busy || running}>
        Pedir à IA para escrever
      </button>
      <button type="button" className="nx-btn" onClick={openPaste} disabled={busy || running}>
        Escrever meu código
      </button>
    </div>
  )

  const situations = candidate?.conformance && (
    <details className="pl-more" open={candidate.conformance.status !== 'passed'}>
      <summary>Ver as {candidate.conformance.summary.total} situações testadas</summary>
      <ul className="pl-checks" aria-label="Situações testadas">
        {candidate.conformance.scenarios.map(item => (
          <li key={item.scenario_id} data-tone={item.status === 'passed' ? 'done' : 'failed'}>
            <span aria-hidden="true">{item.status === 'passed' ? '✓' : '✗'}</span> {scenarioText(item.scenario_id, titles)}
          </li>
        ))}
      </ul>
    </details>
  )

  const render = (entry: TimelineEntry<PluginTimelineKey>): ReactNode => {
    switch (entry.key) {
      case 'missing':
      case 'next':
        return writeCode
      case 'code': {
        const approvedCode = candidate?.status === 'approved' && code
        const restorable = !!snapshot?.origin.run_id && contract.has_reference
        if (!approvedCode && !restorable) return null
        return <>
          {approvedCode && <CodeViewer code={approvedCode} />}
          {restorable && (
            <button type="button" className="pl-link" onClick={onRestore} disabled={busy || running}>Voltar ao código original</button>
          )}
        </>
      }
      case 'new-write':
        return candidate?.provider_error && candidate.status === 'aborted-provider-error'
          ? <p className="pl-meta">Motivo: <code>{candidate.provider_error}</code></p>
          : null
      case 'new-check':
        if (!candidate) return null
        return <>
          {situations}
          {problems.length > 0 && (
            <div className="pl-problems">
              <strong>O que deu errado</strong>
              <ul>{problems.map(line => <li key={line}>{line}</li>)}</ul>
            </div>
          )}
          {failed && code && <CodeViewer code={code} />}
          {candidate.provider_error && candidate.status === 'aborted-host-error' && <p className="pl-meta">Motivo: <code>{candidate.provider_error}</code></p>}
        </>
      case 'new-decision':
        if (!awaiting || !candidate?.candidate_sha256) return null
        return <>
          {code && <CodeViewer code={code} open />}
          <div className="pl-decision">
            <span>
              {candidate.author === 'human'
                ? 'O código só roda se você aprovar.'
                : 'Só você decide se ele substitui o que está rodando.'}
              {!ownsLed && ' Ao aprovar, o LED passa para este plugin.'}
            </span>
            <div className="pl-actions">
              <button type="button" className="nx-btn nx-btn--danger" onClick={() => onReject(candidate.run_id)} disabled={busy}>Recusar</button>
              <button type="button" className="nx-btn nx-btn--primary" onClick={() => onApprove(candidate.run_id, candidate.candidate_sha256!)} disabled={busy}>
                Aprovar e ativar
              </button>
            </div>
          </div>
          <VersionMeta candidate={candidate} />
        </>
      default:
        return null
    }
  }

  return (
    <article className="pl-detail" aria-labelledby={`action-pkg-${id}`}>
      <header className="pl-detail__head" data-tone={led?.tone ?? 'off'}>
        <span className="pl-detail__led"><LedGlyph tone={led?.tone ?? 'off'} size={26} label={led?.text ?? 'Sem o LED'} /></span>
        <div className="pl-detail__title">
          <h2 id={`action-pkg-${id}`}>{contract.title}</h2>
          <p>{ledLine(snapshot, ledOwnerTitle)}</p>
        </div>
        {snapshot && (
          <div className="pl-actions">
            {!ownsLed && (
              <button type="button" className="nx-btn nx-btn--primary" onClick={onActivate} disabled={busy}>Usar o LED aqui</button>
            )}
            <button type="button" className="nx-btn" onClick={onPlace} disabled={busy}>Colocar no painel</button>
          </div>
        )}
      </header>

      {placeMessage && <Notice kind="success" compact className="pl-notice">{placeMessage}</Notice>}
      {error && <Notice kind="error" compact className="pl-notice">{error}</Notice>}

      <section className="pl-section" aria-labelledby={`pl-how-${id}`}>
        <h3 id={`pl-how-${id}`}>Como funciona</h3>
        <HowItWorks spec={contract.spec} summary={contract.description} />
      </section>

      <section className="pl-section" aria-labelledby={`pl-time-${id}`}>
        <h3 id={`pl-time-${id}`}>Linha do tempo</h3>
        <Timeline entries={pluginTimeline(contract, snapshot, candidate, ledOwnerTitle)} label={`Linha do tempo de ${contract.title}`} render={render} />
      </section>
    </article>
  )
}

/** Um plugin na lista: o LED dele, o nome e a única coisa que importa saber agora. */
function PluginTile({ contract, snapshot, candidate, onOpen }: {
  contract: ActionContract
  snapshot: ActionPackageSnapshot | null
  candidate: ActionCandidateSummary | null
  onOpen: () => void
}) {
  const status = pluginStatus(snapshot, candidate)
  const owns = snapshot?.owns_led === true
  const led = owns && snapshot ? ledStatus(snapshot) : null
  const line = status.tone !== 'idle' ? status
    : owns ? { tone: 'owner' as const, text: `Com o LED, ${led?.tone === 'lit' ? 'aceso agora' : 'apagado agora'}` }
    : !snapshot ? status
    : { tone: 'idle' as const, text: 'Sem o LED' }
  return (
    <li>
      <button type="button" className="pl-tile" data-owner={owns || undefined} onClick={onOpen}>
        <span className="pl-tile__led"><LedGlyph tone={led?.tone ?? 'off'} size={18} /></span>
        <span className="pl-tile__name">{contract.title}</span>
        {contract.description && <span className="pl-tile__desc">{contract.description}</span>}
        <span className="pl-tile__status" data-tone={line.tone}>{line.text}</span>
      </button>
    </li>
  )
}

type View = { kind: 'home' } | { kind: 'plugin'; id: string } | { kind: 'new' }

export function ActionPackagesSection({ pluginRequest = null }: { pluginRequest?: PluginRequest | null }) {
  const [packages, setPackages] = useState<ActionPackageSnapshot[] | null>(null)
  const [proposals, setProposals] = useState<ActionProposalSummary[]>([])
  const [proposalDetail, setProposalDetail] = useState<ActionProposalDetail | null>(null)
  const [contracts, setContracts] = useState<ActionContract[]>([])
  const [candidates, setCandidates] = useState<ActionCandidateSummary[]>([])
  const [details, setDetails] = useState<Record<string, ActionCandidateDetail>>({})
  const [busy, setBusy] = useState(false)
  // Cada erro aparece onde aconteceu: 'load' no topo, 'creator' em "Novo plugin", senão no plugin.
  const [error, setError] = useState<{ scope: string; message: string } | null>(null)
  const [llmOptions, setLlmOptions] = useState<LlmOptions | null>(null)
  const [preferredChoice] = useState(savedChoice)
  const [placeMessages, setPlaceMessages] = useState<Record<string, string>>({})
  const [view, setView] = useState<View>(pluginRequest ? { kind: 'new' } : { kind: 'home' })
  const [seenRequest, setSeenRequest] = useState(pluginRequest?.nonce ?? null)
  const alive = useRef(true)
  const top = useRef<HTMLDivElement>(null)

  // Um /plugin do chat abre "Novo plugin" com o pedido escrito.
  if (pluginRequest && pluginRequest.nonce !== seenRequest) {
    setSeenRequest(pluginRequest.nonce)
    setView({ kind: 'new' })
  }

  const go = (next: View) => {
    setView(next)
    setError(null)
    top.current?.scrollIntoView?.({ block: 'start' })
  }

  const load = useCallback(async () => {
    try {
      const [state, next, asked] = await Promise.all([requestActionPackages(), requestCandidates(), requestProposals()])
      if (!alive.current) return
      setPackages(state.packages)
      setContracts(state.contracts)
      setCandidates(next.candidates)
      setProposals(asked.proposals)
      const proposal = latestProposal(asked.proposals)
      if (proposal && !isProposalInProgress(proposal)) {
        const detail = await requestProposalDetail(proposal.proposal_id)
        if (alive.current) setProposalDetail(detail)
      }
      // O código e o registro das tentativas só mudam quando a versão termina.
      for (const { plugin_id: pluginId } of pluginCards(state.contracts, state.packages)) {
        const latest = latestCandidate(next.candidates, pluginId)
        if (latest && !isInProgress(latest)) {
          const detail = await requestCandidateDetail(latest.run_id)
          if (alive.current) setDetails(previous => ({ ...previous, [pluginId]: detail }))
        }
      }
    } catch (cause) {
      if (alive.current) {
        setError({ scope: 'load', message: cause instanceof Error ? cause.message : 'Não foi possível consultar os plugins do LED.' })
      }
    }
  }, [])

  useEffect(() => {
    alive.current = true
    void load()
    requestLlmOptions()
      .then(options => { if (alive.current) setLlmOptions(options) })
      .catch(() => { /* sem lista: o botão de confirmar fica desabilitado */ })
    return () => { alive.current = false }
  }, [load])

  // O LED aceso ou apagado chega pelo socket, sem consultar o Core de novo.
  useEffect(() => {
    const apply = (event: Event) => {
      const snapshot = (event as CustomEvent<unknown>).detail
      if (!isActionSnapshot(snapshot)) return
      setPackages(previous => previous?.map(item => item.plugin_id === snapshot.plugin_id ? snapshot : item) ?? previous)
    }
    window.addEventListener(ACTION_PACKAGE_EVENT, apply)
    return () => window.removeEventListener(ACTION_PACKAGE_EVENT, apply)
  }, [])

  // Enquanto a IA trabalha, acompanha as etapas; parado, não consulta nada.
  const working = candidates.some(candidate => isInProgress(candidate)) || isProposalInProgress(latestProposal(proposals))
  useEffect(() => {
    if (!working) return
    const timer = window.setInterval(() => void load(), POLL_MS)
    return () => window.clearInterval(timer)
  }, [working, load])

  const act = async (scope: string, action: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (cause) {
      setError({ scope, message: cause instanceof Error ? cause.message : 'O Nexus Core recusou o pedido.' })
    } finally {
      await load()
      if (alive.current) setBusy(false)
    }
  }

  if (packages === null && !error) return null

  const cards = pluginCards(contracts, packages ?? [])
  const owner = packages?.find(item => item.owns_led) ?? null
  const ownerTitle = owner ? cards.find(item => item.plugin_id === owner.plugin_id)?.title ?? owner.plugin_id : null
  const proposal = latestProposal(proposals)
  const openProposal = proposal && (isProposalInProgress(proposal) || proposal.status === 'awaiting-human-review') ? proposal : null
  const selected = view.kind === 'plugin' ? cards.find(item => item.plugin_id === view.id) ?? null : null

  return (
    <div className="pl-led" ref={top}>
      {error?.scope === 'load' && <Notice kind="error">{error.message}</Notice>}

      {view.kind === 'new' && <div className="pl-view" key="new">
        <BackLink onClick={() => go({ kind: 'home' })} />
        <header className="pl-page-head">
          <h2>Novo plugin</h2>
          <p>Você descreve, a IA propõe e você aprova. Cada etapa aparece aqui embaixo, na ordem.</p>
        </header>
        <PluginCreator
          proposal={proposal}
          detail={proposalDetail}
          llmOptions={llmOptions}
          preferredChoice={preferredChoice}
          busy={busy || working}
          incoming={pluginRequest}
          error={error?.scope === 'creator' ? error.message : null}
          onPropose={(request, choice) => { saveChoice(choice); void act('creator', () => startProposal(request, choice)) }}
          onApprove={(proposalId, sha256) => void act('creator', async () => {
            await approveProposal(proposalId, sha256)
            if (alive.current && proposal?.plugin_id) go({ kind: 'plugin', id: proposal.plugin_id })
          })}
          onReject={proposalId => void act('creator', () => rejectProposal(proposalId))}
        />
      </div>}

      {selected && <div className="pl-view" key={`plugin-${selected.plugin_id}`}>
        <BackLink onClick={() => go({ kind: 'home' })} />
        <PluginDetail
          key={selected.plugin_id}
          contract={selected}
          snapshot={packages?.find(item => item.plugin_id === selected.plugin_id) ?? null}
          ledOwnerTitle={ownerTitle}
          candidate={latestCandidate(candidates, selected.plugin_id)}
          detail={details[selected.plugin_id] ?? null}
          busy={busy}
          error={error?.scope === selected.plugin_id ? error.message : null}
          llmOptions={llmOptions}
          preferredChoice={preferredChoice}
          onGenerate={choice => { saveChoice(choice); void act(selected.plugin_id, () => startGeneration(selected.plugin_id, choice)) }}
          onPaste={code => void act(selected.plugin_id, () => submitPastedCode(selected.plugin_id, code))}
          onApprove={(runId, sha256) => void act(selected.plugin_id, () => approveCandidate(runId, sha256))}
          onReject={runId => void act(selected.plugin_id, () => rejectCandidate(runId))}
          onRestore={() => void act(selected.plugin_id, () => restoreReferenceCode(selected.plugin_id))}
          onActivate={() => void act(selected.plugin_id, () => activatePlugin(selected.plugin_id))}
          onPlace={() => void act(selected.plugin_id, async () => {
            const result = await placeActionWidget(selected.plugin_id)
            if (alive.current) setPlaceMessages(previous => ({ ...previous, [selected.plugin_id]: result.message }))
          })}
          placeMessage={placeMessages[selected.plugin_id] ?? null}
        />
      </div>}

      {(view.kind === 'home' || (view.kind === 'plugin' && !selected)) && <div className="pl-view" key="home">
        <header className="pl-page-head pl-page-head--row">
          <div>
            <h2>Seus plugins</h2>
            <p>Há um LED só: o plugin que está com ele é o que roda.</p>
          </div>
          <button type="button" className="nx-btn nx-btn--primary" onClick={() => go({ kind: 'new' })}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
              <path d="M12 5v14M5 12h14" />
            </svg>
            Novo plugin
          </button>
        </header>
        <ul className="pl-tiles">
          {openProposal && (
            <li>
              <button type="button" className="pl-tile pl-tile--new" onClick={() => go({ kind: 'new' })}>
                <span className="pl-tile__led pl-tile__spark" aria-hidden="true">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round">
                    <path d="M10 3.5l1.6 4.4L16 9.5l-4.4 1.6L10 15.5l-1.6-4.4L4 9.5l4.4-1.6Z" />
                  </svg>
                </span>
                <span className="pl-tile__name">{openProposal.title ?? 'Plugin novo'}</span>
                <span className="pl-tile__desc">“{openProposal.request}”</span>
                <span className="pl-tile__status" data-tone={openProposal.status === 'awaiting-human-review' ? 'attention' : 'working'}>
                  {openProposal.status === 'awaiting-human-review' ? 'Proposta esperando sua aprovação' : 'A IA está montando a proposta…'}
                </span>
              </button>
            </li>
          )}
          {cards.map(contract => (
            <PluginTile
              key={contract.plugin_id}
              contract={contract}
              snapshot={packages?.find(item => item.plugin_id === contract.plugin_id) ?? null}
              candidate={latestCandidate(candidates, contract.plugin_id)}
              onOpen={() => go({ kind: 'plugin', id: contract.plugin_id })}
            />
          ))}
        </ul>
      </div>}
    </div>
  )
}
