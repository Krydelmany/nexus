import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import type { ActionCandidateDetail, ActionCandidateSummary, ActionPackageSnapshot } from 'shared-types'
import { Notice } from '../shared/Notice'
import {
  approveCandidate,
  placeActionWidget,
  rejectCandidate,
  requestActionPackages,
  requestCandidateDetail,
  requestCandidates,
  requestLlmOptions,
  restoreReferenceCode,
  startGeneration,
  type LlmChoice,
  type LlmOptions,
} from './actionCandidatesApi'
import {
  candidateHeadline,
  candidateSteps,
  initialChoice,
  isInProgress,
  latestCandidate,
  scenarioText,
  shortSha,
  type CandidateStep,
} from './actionCandidatesModel'

/*
 * Plugins de botão (como a luz de foco): a IA escreve o código, o Nexus confere e
 * testa num LED simulado, e só uma pessoa aprova. Nada roda fora do teste antes
 * do clique em "Aprovar e ativar".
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

const STEP_ICONS: Record<CandidateStep['tone'], ReactNode> = {
  done: <path d="M8 12.5l2.7 2.7L16 9.5" />,
  failed: <path d="M9 9l6 6M15 9l-6 6" />,
  warning: <path d="M12 8v5M12 16h.01" />,
  waiting: <circle cx="12" cy="12" r="2.2" />,
  unknown: <path d="M8.5 12h7" />,
}

function CandidateTrack({ steps }: { steps: CandidateStep[] }) {
  return (
    <ol className="plugins-track plugins-track--four" aria-label="Caminho da versão escrita pela IA">
      {steps.map((step, index) => (
        <li key={step.key} className="plugins-track__step" data-tone={step.tone}>
          <div className="plugins-track__link">
            <span className="plugins-track__dot" aria-hidden="true">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                {STEP_ICONS[step.tone]}
              </svg>
            </span>
            <span className="plugins-track__text">
              <span className="plugins-track__title">{index + 1}. {step.title}</span>
              <span className="plugins-track__status">{step.status}</span>
            </span>
          </div>
        </li>
      ))}
    </ol>
  )
}

export interface ActionPackageCardProps {
  snapshot: ActionPackageSnapshot
  candidate: ActionCandidateSummary | null
  detail: ActionCandidateDetail | null
  busy: boolean
  error: string | null
  llmOptions: LlmOptions | null
  /** Escolha que a tela abre selecionada (última usada aqui, senão a do chat). */
  preferredChoice?: LlmChoice | null
  onGenerate: (choice: LlmChoice) => void
  onApprove: (runId: string, sha256: string) => void
  onReject: (runId: string) => void
  onRestore: () => void
  onPlace: () => void
  /** Resposta do último "Colocar no painel". */
  placeMessage?: string | null
}

export function ActionPackageCard({
  snapshot, candidate, detail, busy, error, llmOptions, preferredChoice, onGenerate, onApprove, onReject, onRestore,
  onPlace, placeMessage,
}: ActionPackageCardProps) {
  const [confirming, setConfirming] = useState(false)
  const [picked, setPicked] = useState<LlmChoice | null>(null)
  const providers = llmOptions?.providers ?? []
  const choice = picked ?? (llmOptions
    ? initialChoice(providers, [preferredChoice, llmOptions.default].filter((item): item is LlmChoice => !!item))
    : null)
  const chosenProvider = providers.find(item => item.id === choice?.provider)
  const origin = snapshot.origin
  const running = isInProgress(candidate)
  const awaiting = candidate?.status === 'awaiting-human-review' && !!candidate.candidate_sha256
  const code = detail?.run_id === candidate?.run_id ? detail?.code ?? null : null
  const title = snapshot.plugin_id === 'focus-light' ? 'Luz de foco' : snapshot.plugin_id

  return (
    <article className="nx-card action-pkg" aria-labelledby={`action-pkg-${snapshot.plugin_id}`}>
      <div className="action-pkg__head">
        <div>
          <h3 id={`action-pkg-${snapshot.plugin_id}`}>{title}</h3>
          <p className="action-pkg__origin">
            {origin.author === 'llm'
              ? <>Rodando agora: <strong>código da IA</strong>, aprovado por você{origin.approved_at ? ` em ${new Date(origin.approved_at).toLocaleString('pt-BR')}` : ''}.</>
              : <>Rodando agora: <strong>código escrito por pessoa</strong>.</>}
          </p>
        </div>
        <div className="action-pkg__actions">
          <button type="button" className="nx-btn" onClick={onPlace} disabled={busy}>
            Colocar no painel
          </button>
          {origin.author === 'llm' && (
            <button type="button" className="nx-btn" onClick={onRestore} disabled={busy || running}>
              Voltar ao código da pessoa
            </button>
          )}
          {!confirming && (
            <button type="button" className="nx-btn nx-btn--primary" onClick={() => setConfirming(true)} disabled={busy || running}>
              Pedir à IA para escrever
            </button>
          )}
        </div>
      </div>

      {confirming && (
        <div className="action-pkg__confirm" role="group" aria-label="Confirmar pedido à IA">
          <span>Escolha qual IA vai escrever. Isso chama a IA de verdade e tem um custo pequeno. O código só roda depois que você aprovar.</span>
          {/* Segmentados como as versões acima: o <select> nativo abre a paleta do SO, fora do tema. */}
          <div className="action-pkg__choice">
            <span className="action-pkg__choice-label">Provedor</span>
            <div className="plugins-versions" role="radiogroup" aria-label="Provedor">
              {providers.map(item => (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={choice?.provider === item.id}
                  className="plugins-segment"
                  disabled={!item.available}
                  title={item.available ? undefined : 'Sem chave configurada no Nexus Core'}
                  onClick={() => setPicked({ provider: item.id, model: item.default_model })}
                >
                  {item.label}
                  {!item.available && <span className="plugins-segment__meta">sem chave</span>}
                </button>
              ))}
            </div>
            <span className="action-pkg__choice-label">Modelo</span>
            <div className="plugins-versions" role="radiogroup" aria-label="Modelo">
              {(chosenProvider?.models ?? []).map(item => (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={choice?.model === item.id}
                  className="plugins-segment"
                  onClick={() => choice && setPicked({ provider: choice.provider, model: item.id })}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
          <div className="action-pkg__actions">
            <button type="button" className="nx-btn" onClick={() => setConfirming(false)}>Cancelar</button>
            <button
              type="button"
              className="nx-btn nx-btn--primary"
              disabled={!choice}
              onClick={() => { if (choice) { setConfirming(false); onGenerate(choice) } }}
            >
              Sim, pedir
            </button>
          </div>
          {!choice && llmOptions && <span>Nenhum provedor tem chave configurada no Nexus Core.</span>}
        </div>
      )}

      {placeMessage && <Notice kind="success" compact className="action-pkg__notice">{placeMessage}</Notice>}
      {error && <Notice kind="error" compact className="action-pkg__notice">{error}</Notice>}

      {candidate && <>
        <p className="action-pkg__headline" role="status">{candidateHeadline(candidate)}</p>
        <CandidateTrack steps={candidateSteps(candidate, detail?.run_id === candidate.run_id ? detail : null)} />

        {candidate.conformance && (
          <div className="plugins-scenarios action-pkg__scenarios" aria-label="Situações testadas">
            {candidate.conformance.scenarios.map(item => (
              <span key={item.scenario_id} className="plugins-chip" data-tone={item.status === 'passed' ? 'done' : 'failed'}>
                {item.status === 'passed' ? '✓' : '✗'} {scenarioText(item.scenario_id)}
              </span>
            ))}
          </div>
        )}

        {candidate.provider_error && candidate.status === 'aborted-provider-error' && (
          <p className="action-pkg__meta">Motivo: <code>{candidate.provider_error}</code></p>
        )}

        {code && (
          <details className="action-pkg__code" open={awaiting}>
            <summary>Ler o código ({code.split('\n').length} linhas)</summary>
            <pre><code>{code}</code></pre>
          </details>
        )}

        <p className="action-pkg__meta">
          {candidate.model && <>Modelo <code>{candidate.model}</code> · </>}
          {candidate.tokens_in + candidate.tokens_out > 0 && <>{(candidate.tokens_in + candidate.tokens_out).toLocaleString('pt-BR')} tokens · </>}
          Impressão digital <code title={candidate.candidate_sha256 ?? undefined}>{shortSha(candidate.candidate_sha256)}</code>
        </p>

        {awaiting && candidate.candidate_sha256 && (
          <div className="action-pkg__decision">
            <span>A IA não aprova o próprio código. Só você decide se ele substitui o que está rodando.</span>
            <div className="action-pkg__actions">
              <button type="button" className="nx-btn nx-btn--danger" onClick={() => onReject(candidate.run_id)} disabled={busy}>
                Recusar
              </button>
              <button type="button" className="nx-btn nx-btn--primary" onClick={() => onApprove(candidate.run_id, candidate.candidate_sha256!)} disabled={busy}>
                Aprovar e ativar
              </button>
            </div>
          </div>
        )}
      </>}
    </article>
  )
}

export function ActionPackagesSection() {
  const [packages, setPackages] = useState<ActionPackageSnapshot[] | null>(null)
  const [candidates, setCandidates] = useState<ActionCandidateSummary[]>([])
  const [details, setDetails] = useState<Record<string, ActionCandidateDetail>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [llmOptions, setLlmOptions] = useState<LlmOptions | null>(null)
  const [preferredChoice] = useState(savedChoice)
  const [placeMessages, setPlaceMessages] = useState<Record<string, string>>({})
  const alive = useRef(true)

  const load = useCallback(async () => {
    try {
      const [nextPackages, next] = await Promise.all([requestActionPackages(), requestCandidates()])
      if (!alive.current) return
      setPackages(nextPackages)
      setCandidates(next.candidates)
      // O código e o registro das tentativas só mudam quando a versão termina.
      for (const pkg of nextPackages) {
        const latest = latestCandidate(next.candidates, pkg.plugin_id)
        if (latest && !isInProgress(latest)) {
          const detail = await requestCandidateDetail(latest.run_id)
          if (alive.current) setDetails(previous => ({ ...previous, [pkg.plugin_id]: detail }))
        }
      }
    } catch (cause) {
      if (alive.current) setError(cause instanceof Error ? cause.message : 'Não foi possível consultar os plugins de botão.')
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

  // Enquanto a IA trabalha, acompanha as etapas; parado, não consulta nada.
  const working = candidates.some(candidate => isInProgress(candidate))
  useEffect(() => {
    if (!working) return
    const timer = window.setInterval(() => void load(), POLL_MS)
    return () => window.clearInterval(timer)
  }, [working, load])

  const act = async (action: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'O Nexus Core recusou o pedido.')
    } finally {
      await load()
      if (alive.current) setBusy(false)
    }
  }

  if (packages === null && !error) return null

  return (
    <section className="nx-page__section action-pkgs" aria-labelledby="action-pkgs-title">
      <h2 className="nx-page__title" id="action-pkgs-title">Plugins de botão</h2>
      <p className="nx-page__lead">
        A IA escreve o código, o Nexus confere as regras e testa num LED simulado. Ele só passa a rodar quando você aprova.
      </p>
      {error && !packages && <Notice kind="error">{error}</Notice>}
      {packages?.map(snapshot => (
        <ActionPackageCard
          key={snapshot.plugin_id}
          snapshot={snapshot}
          candidate={latestCandidate(candidates, snapshot.plugin_id)}
          detail={details[snapshot.plugin_id] ?? null}
          busy={busy}
          error={error}
          llmOptions={llmOptions}
          preferredChoice={preferredChoice}
          onGenerate={choice => { saveChoice(choice); void act(() => startGeneration(snapshot.plugin_id, choice)) }}
          onApprove={(runId, sha256) => void act(() => approveCandidate(runId, sha256))}
          onReject={runId => void act(() => rejectCandidate(runId))}
          onRestore={() => void act(() => restoreReferenceCode(snapshot.plugin_id))}
          onPlace={() => void act(async () => {
            const result = await placeActionWidget(snapshot.plugin_id)
            if (alive.current) setPlaceMessages(previous => ({ ...previous, [snapshot.plugin_id]: result.message }))
          })}
          placeMessage={placeMessages[snapshot.plugin_id] ?? null}
        />
      ))}
    </section>
  )
}
