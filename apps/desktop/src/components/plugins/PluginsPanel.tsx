import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import type { CatalogPackage, PluginCatalog, PluginReview, PluginVersion } from 'shared-types'
import { Notice } from '../shared/Notice'
import { Skeleton, SkeletonRegion, SkeletonText } from '../shared/Skeleton'
import { ActionPackagesSection } from './ActionPackagesSection'
import type { PluginRequest } from './PluginCreator'
import { newestVersionFirst, requestPluginCatalog } from './pluginCatalogApi'
import {
  DEPLOYMENT_LABELS,
  VERSION_LABELS,
  capabilityLabel,
  conditionLabel,
  defaultVersion,
  failureBehavior,
  formatDuration,
  journey,
  packageAuthor,
  packageTitle,
  reasonText,
  scenarioLabel,
  shortHash,
  thresholdLabel,
  unitLabel,
  type JourneyStep,
  type StepKey,
  type StepTone,
} from './pluginsModel'
import '../shared/page.css'
import './plugins.css'

const AUTHOR_LABELS = { human: 'Escrito por pessoa', llm: 'Gerado por IA' } as const

const TONE_ICONS: Record<StepTone, ReactNode> = {
  done: <path d="M8 12.5l2.7 2.7L16 9.5" />,
  failed: <path d="M9 9l6 6M15 9l-6 6" />,
  warning: <path d="M12 8v5M12 16h.01" />,
  waiting: <circle cx="12" cy="12" r="2.2" />,
  unknown: <path d="M8.5 12h7" />,
}

const TONE_NAMES: Record<StepTone, string> = {
  done: 'concluída', failed: 'com falha', warning: 'com alerta', waiting: 'pendente', unknown: 'sem registro',
}

function stepAnchor(key: StepKey) {
  return `plugin-step-${key}`
}

function Reason({ code }: { code: string }) {
  const text = reasonText(code)
  return <span className="plugins-reason">{text ?? 'O backend registrou um motivo sem tradução disponível.'} <code>{code}</code></span>
}

function Row({ label, hint, children }: { label: string; hint?: ReactNode; children?: ReactNode }) {
  return (
    <div className="nx-row plugins-row">
      <div className="nx-row__text">
        <span className="nx-row__label">{label}</span>
        {hint && <span className="nx-row__hint">{hint}</span>}
      </div>
      {children !== undefined && <div className="plugins-row__value">{children}</div>}
    </div>
  )
}

function Missing({ children }: { children: ReactNode }) {
  return <p className="plugins-missing">{children}</p>
}

function JourneyTrack({ steps }: { steps: JourneyStep[] }) {
  return (
    <ol className="plugins-track" aria-label="Jornada desta versão">
      {steps.map((step, index) => (
        <li key={step.key} className="plugins-track__step" data-tone={step.tone}>
          <a href={`#${stepAnchor(step.key)}`} className="plugins-track__link">
            <span className="plugins-track__dot" aria-hidden="true">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                {TONE_ICONS[step.tone]}
              </svg>
            </span>
            <span className="plugins-track__text">
              <span className="plugins-track__title">{index + 1}. {step.title}</span>
              <span className="plugins-track__status">{step.status}</span>
            </span>
            <span className="nx-visually-hidden">({TONE_NAMES[step.tone]})</span>
          </a>
        </li>
      ))}
    </ol>
  )
}

function StepSection({ step, index, children }: { step: JourneyStep; index: number; children: ReactNode }) {
  return (
    <section className="nx-page__section plugins-step" id={stepAnchor(step.key)} aria-labelledby={`${stepAnchor(step.key)}-title`} data-tone={step.tone}>
      <div className="plugins-step__head">
        <span className="plugins-step__number" aria-hidden="true">{index + 1}</span>
        <div>
          <h2 className="nx-page__title" id={`${stepAnchor(step.key)}-title`}>{step.title}</h2>
          <p className="nx-page__lead">{step.explain}</p>
        </div>
        <span className="plugins-pill" data-tone={step.tone}>{step.status}</span>
      </div>
      <div className="nx-card">{children}</div>
    </section>
  )
}

function ContractRows({ review }: { review: PluginReview }) {
  const { policy } = review
  const unit = unitLabel(policy.temperature_unit)
  return <>
    <Row label="Pode usar" hint="Só isto. Qualquer outro pedido ao hardware é negado pelo broker.">
      <ul className="plugins-list">
        {review.capabilities.map(capability => (
          <li key={capability.requirement_id}>
            {capabilityLabel(capability) ?? 'Recurso sem descrição'} <code>{capability.capability}/{capability.operation}</code>
          </li>
        ))}
      </ul>
    </Row>
    <Row label="Regra de decisão" hint="Avaliada a cada ciclo, com a leitura que o broker já validou.">
      LED liga quando a temperatura for {thresholdLabel(policy)}
    </Row>
    <Row label="Leituras aceitas" hint="Fora disso a leitura é recusada e o LED fica desligado.">
      {policy.temperature_valid_min} a {policy.temperature_valid_max} {unit}, com até {formatDuration(policy.freshness_ttl_ms)} de idade, entregue em até {formatDuration(policy.read_timeout_ms)}
    </Row>
    <Row label="Comandos vindos de fora" hint="O plugin não expõe ações para o chat nem para a interface.">
      Nenhum
    </Row>
  </>
}

function AssessmentRows({ version }: { version: PluginVersion }) {
  const { assessment, review } = version
  return <>
    <Row label="Resultado" hint={assessment ? <time dateTime={assessment.created_at}>{new Date(assessment.created_at).toLocaleString('pt-BR')}</time> : 'Nenhuma avaliação registrada para esta versão.'}>
      {assessment ? (assessment.status === 'passed' ? 'Passou' : 'Reprovado') : 'Sem avaliação'}
    </Row>
    {review && <Row label="Situações testadas" hint="O host escolhe os testes; o pacote não pode remover nenhum.">
      {review.required_scenario_families.length} tipos de situação
    </Row>}
    {review && <div className="plugins-scenarios">
      {review.required_scenario_families.map(family => (
        <span key={family} className="plugins-chip" title={family}>{scenarioLabel(family) ?? family}</span>
      ))}
    </div>}
    {review && <Row label="Regras de segurança usadas no teste">
      {conditionLabel(review.evidence.condition) ?? review.evidence.condition}
    </Row>}
    {assessment && assessment.verification_codes.length > 0 && (
      <Row label="Restrições registradas" hint="Um resultado positivo não garante elegibilidade quando há restrições.">
        <ul className="plugins-list">{assessment.verification_codes.map((code, index) => <li key={`${index}-${code}`}><code>{code}</code></li>)}</ul>
      </Row>
    )}
  </>
}

function ExecutionRows({ pkg, version }: { pkg: CatalogPackage; version: PluginVersion }) {
  const deployment = pkg.deployment
  const isActive = deployment?.active_version === version.version
  const rolledBack = deployment?.last_reason === 'deployment-rolled-back'
    && (deployment.active_version === version.version || deployment.previous_version === version.version)
  return <>
    <Row label="Seleção registrada" hint={deployment ? <Reason code={deployment.last_reason} /> : undefined}>
      {!deployment ? 'Nenhuma versão selecionada' : isActive ? DEPLOYMENT_LABELS[deployment.state] : `Rodando outra versão (${deployment.active_version ?? 'nenhuma'})`}
    </Row>
    {deployment && <Row label="Versão anterior">{deployment.previous_version ?? 'Nenhuma'}</Row>}
    {rolledBack && deployment && (
      <Row label="Retorno de versão">
        Rollback registrado: origem {deployment.previous_version ?? 'desconhecida'}, destino {deployment.active_version ?? 'nenhum'}, motivo <code>{deployment.last_reason}</code>.
      </Row>
    )}
    <div className="plugins-card-note">
      <Notice kind="info" compact>
        Este é o registro da seleção. O Desktop não observa o executor: ele não confirma execução atual nem hardware online.
      </Notice>
    </div>
  </>
}

function SafetyRows({ version }: { version: PluginVersion }) {
  const review = version.review
  return <>
    {version.state === 'quarantined' && (
      <div className="plugins-card-note">
        <Notice kind="error" compact>Em quarentena: ações estão bloqueadas.</Notice>
      </div>
    )}
    {review ? <>
      <Row label="Estado seguro" hint="É o que o host faz sozinho, sem depender do código do plugin.">
        LED {review.policy.safe_state_on ? 'ligado' : 'desligado'} em até {formatDuration(review.policy.safe_state_timeout_ms)}
      </Row>
      <Row label="Confirmação do LED" hint="Sem confirmação do adaptador, o comando conta como falha.">
        {review.policy.confirmation_required ? 'Exigida' : 'Não exigida'}
      </Row>
      {review.capabilities.map(capability => (
        <Row key={capability.requirement_id} label={`Se faltar: ${capabilityLabel(capability) ?? capability.capability}`}>
          Na instalação: {failureBehavior(capability.unavailable_at_install) ?? capability.unavailable_at_install}. Durante o uso: {failureBehavior(capability.unavailable_at_runtime) ?? capability.unavailable_at_runtime}.
        </Row>
      ))}
    </> : <Missing>As regras de segurança desta versão não foram exibidas pelo backend. Elas aparecem quando a versão tem revisão registrada.</Missing>}
  </>
}

function CycleDiagram({ review }: { review: PluginReview | null | undefined }) {
  const policy = review?.policy
  const steps: Array<{ actor: 'Host' | 'Plugin' | 'Broker'; text: string }> = [
    { actor: 'Host', text: 'Inicia o plugin num processo separado, sem importar bibliotecas nem abrir arquivos.' },
    { actor: 'Plugin', text: 'Pede ao broker a leitura do sensor de temperatura.' },
    { actor: 'Broker', text: policy
      ? `Confere a permissão, lê o sensor e valida a leitura: faixa de ${policy.temperature_valid_min} a ${policy.temperature_valid_max} ${unitLabel(policy.temperature_unit)}, idade de até ${formatDuration(policy.freshness_ttl_ms)} e unidade.`
      : 'Confere a permissão, lê o sensor e valida a leitura: faixa, idade e unidade.' },
    { actor: 'Plugin', text: policy ? `Decide: temperatura ${thresholdLabel(policy)} liga o LED; abaixo disso, desliga.` : 'Decide se o LED deve ficar ligado ou desligado.' },
    { actor: 'Broker', text: 'Confere o comando e aciona o LED, exigindo a confirmação do adaptador.' },
    { actor: 'Host', text: policy ? `Se qualquer passo falhar, desliga o LED em até ${formatDuration(policy.safe_state_timeout_ms)} e registra o motivo.` : 'Se qualquer passo falhar, desliga o LED e registra o motivo.' },
  ]
  return (
    <section className="nx-page__section" aria-labelledby="plugins-cycle-title">
      <h2 className="nx-page__title" id="plugins-cycle-title">Um ciclo, passo a passo</h2>
      <p className="nx-page__lead">Ilustração do caminho de um ciclo deste plugin. Não é um ciclo registrado.</p>
      <ol className="plugins-cycle">
        {steps.map((step, index) => (
          <li key={index} className="plugins-cycle__step" data-actor={step.actor}>
            <span className="plugins-cycle__actor">{step.actor}</span>
            <span className="plugins-cycle__text">{step.text}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}

function TechnicalDetails({ pkg, version }: { pkg: CatalogPackage; version: PluginVersion }) {
  const review = version.review
  const hashes: Array<[string, string]> = review ? [
    ['Pacote', review.evidence.package_sha256],
    ['Backend', review.evidence.backend_sha256],
    ['PluginSpec', review.evidence.pluginspec_sha256],
    ['Binding', review.evidence.provider_binding_sha256],
    ['Suite', review.evidence.suite_sha256],
    ['Artefato', review.evidence.artifact_sha256],
  ] : []
  return (
    <section className="nx-page__section" aria-labelledby="plugins-tech-title">
      <details className="plugins-tech">
        <summary><h2 className="nx-page__title" id="plugins-tech-title">Detalhes técnicos</h2></summary>
        <dl className="plugins-tech__grid">
          <div><dt>Pacote</dt><dd><code>{pkg.package_id}</code></dd></div>
          <div><dt>Versão e revisão</dt><dd>{version.version} (revisão {version.revision})</dd></div>
          <div><dt>Último motivo da versão</dt><dd><code>{version.last_reason}</code></dd></div>
          {review && <>
            <div><dt>Evidência</dt><dd>{review.evidence.status === 'passed' ? 'Passou' : 'Falhou'}: condição {review.evidence.condition}, política {review.evidence.policy_origin}</dd></div>
            <div><dt>Contrato do oráculo</dt><dd>{review.oracle_contract_version}</dd></div>
            <div><dt>Interface</dt><dd>widgets {review.widget_types.join(', ')}; campos {review.state_fields.join(', ')}</dd></div>
            {review.providers.map(provider => (
              <div key={provider.requirement_id}><dt>Binding de {provider.requirement_id}</dt><dd><code>{provider.provider_binding_id}</code> (API {provider.provider_api_version})</dd></div>
            ))}
          </>}
          {hashes.map(([label, value]) => <div key={label}><dt>Hash do {label}</dt><dd><code>{value}</code></dd></div>)}
        </dl>
        {!review && <Missing>Esta versão não tem revisão registrada; hashes de evidência e bindings não estão disponíveis.</Missing>}
      </details>
    </section>
  )
}

export function PluginDetails({ pkg, versionId, onSelectVersion }: { pkg: CatalogPackage; versionId?: string; onSelectVersion?: (version: string) => void }) {
  const version = pkg.versions.find(entry => entry.version === versionId) ?? defaultVersion(pkg)
  const steps = journey(pkg, version)
  const author = packageAuthor(pkg.package_id)
  const versions = [...pkg.versions].sort(newestVersionFirst)
  const review = version.review
  const byKey = (key: StepKey) => steps.findIndex(step => step.key === key)
  const step = (key: StepKey) => steps[byKey(key)]

  return (
    <article className="plugins-detail" aria-label={`Detalhes de ${pkg.package_id}`}>
      <header className="plugins-hero">
        <div className="plugins-hero__title">
          <h2>{packageTitle(pkg.package_id)}</h2>
          <span className="plugins-hero__id"><code>{pkg.package_id}</code></span>
        </div>
        <div className="plugins-hero__chips">
          {author && <span className="plugins-pill" data-author={author}>{AUTHOR_LABELS[author]}</span>}
          <span className="plugins-pill" data-state={version.state}>{VERSION_LABELS[version.state]}</span>
        </div>
      </header>

      {versions.length > 1 && (
        <div className="plugins-versions" role="radiogroup" aria-label="Versões do pacote">
          {versions.map(entry => (
            <button
              key={entry.version}
              type="button"
              role="radio"
              aria-checked={entry.version === version.version}
              className="plugins-segment"
              onClick={() => onSelectVersion?.(entry.version)}
            >
              Versão {entry.version}
              <span className="plugins-segment__meta">{VERSION_LABELS[entry.state]}</span>
            </button>
          ))}
        </div>
      )}

      <JourneyTrack steps={steps} />

      <StepSection step={step('contract')} index={byKey('contract')}>
        {review ? <ContractRows review={review} /> : <Missing>O contrato só é exibido para versões com revisão registrada. Ele existe no pacote, mas o catálogo não o publica nesta etapa.</Missing>}
      </StepSection>

      <StepSection step={step('package')} index={byKey('package')}>
        <Row label="Quem escreveu" hint={author === 'llm' ? 'A IA só gera o código; ela não aprova nem escolhe os próprios testes.' : undefined}>
          {author ? AUTHOR_LABELS[author] : 'Não identificado pelo nome do pacote'}
        </Row>
        <Row label="Versão">{version.version} (revisão {version.revision})</Row>
        <Row label="Impressão digital do código" hint="Qualquer mudança no código muda este valor e invalida a avaliação anterior.">
          {review ? <code>{shortHash(review.evidence.backend_sha256)}</code> : 'Não exibida para esta versão'}
        </Row>
      </StepSection>

      <StepSection step={step('assessment')} index={byKey('assessment')}>
        <AssessmentRows version={version} />
      </StepSection>

      <StepSection step={step('approval')} index={byKey('approval')}>
        <Row label="Situação da versão" hint={<Reason code={version.last_reason} />}>
          {VERSION_LABELS[version.state]}
        </Row>
        <Row label="Quem decide" hint="A aprovação é um ato explícito no host, feito depois da avaliação.">
          Uma pessoa
        </Row>
      </StepSection>

      <StepSection step={step('execution')} index={byKey('execution')}>
        <ExecutionRows pkg={pkg} version={version} />
      </StepSection>

      <StepSection step={step('safety')} index={byKey('safety')}>
        <SafetyRows version={version} />
      </StepSection>

      <CycleDiagram review={review} />
      <TechnicalDetails pkg={pkg} version={version} />
    </article>
  )
}

function CatalogSkeleton() {
  return (
    <SkeletonRegion label="Consultando catálogo">
      <div className="plugins-packages">{[0, 1].map(index => <Skeleton key={index} width={180} height={52} radius={12} />)}</div>
      <div className="plugins-track plugins-track--skeleton">{[0, 1, 2, 3, 4, 5].map(index => <Skeleton key={index} height={54} radius={12} />)}</div>
      <div className="nx-page__section"><Skeleton width="30%" height={16} /><SkeletonText lines={3} /></div>
    </SkeletonRegion>
  )
}

/** O experimento do TCC (thermal-guardian): o registro de cada versão, do contrato à segurança. */
function ExperimentCatalog() {
  const [catalog, setCatalog] = useState<PluginCatalog | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [versionBySelected, setVersionBySelected] = useState<Record<string, string>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null)
  const request = useRef<AbortController | null>(null)
  const refresh = useCallback(async () => {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setLoading(true)
    setError(null)
    try {
      const result = await requestPluginCatalog(controller.signal)
      if (controller.signal.aborted || request.current !== controller) return
      result.packages.sort((a, b) => a.package_id < b.package_id ? -1 : a.package_id > b.package_id ? 1 : 0)
      setCatalog(result)
      setSelected(previous => result.packages.some(p => p.package_id === previous) ? previous : result.packages[0]?.package_id ?? null)
      setUpdatedAt(new Date())
    } catch (cause) {
      if (controller.signal.aborted || request.current !== controller) return
      setError(cause instanceof Error ? cause.message : 'Não foi possível consultar o catálogo.')
    } finally {
      if (!controller.signal.aborted && request.current === controller) setLoading(false)
    }
  }, [])
  useEffect(() => {
    void refresh()
    return () => request.current?.abort()
  }, [refresh])
  const pkg = catalog?.packages.find(p => p.package_id === selected)

  return <>
    <div className="plugins-experiment__intro">
      <p>
        Os plugins do experimento seguem o mesmo caminho: um contrato diz o que podem fazer, o host testa o código, uma
        pessoa aprova e só então eles rodam, sempre atrás do broker. Esta aba mostra o registro de cada versão.
      </p>
      <div className="plugins-experiment__refresh">
        <button type="button" className="nx-btn" onClick={() => void refresh()} disabled={loading}>
          {loading ? 'Atualizando…' : 'Atualizar'}
        </button>
        <span className="plugins-query">
          {updatedAt ? <>Consultado em <time dateTime={updatedAt.toISOString()}>{updatedAt.toLocaleString('pt-BR')}</time></> : 'Nenhuma consulta concluída.'}
        </span>
      </div>
    </div>

    {error && <Notice kind="error" className="plugins-notice">{catalog && <strong>Dados desatualizados. </strong>}{error}</Notice>}

    {loading && !catalog && <CatalogSkeleton />}

    {catalog?.packages.length === 0 && (
      <div className="plugins-empty">
        <strong>Nenhum plugin registrado</strong>
        <span>Pacotes preparados pela CLI de ciclo de vida aparecem aqui depois de atualizar.</span>
      </div>
    )}

    {catalog && catalog.packages.length > 0 && <>
      <nav className="plugins-packages" aria-label="Pacotes">
        {catalog.packages.map(entry => {
          const author = packageAuthor(entry.package_id)
          return (
            <button
              key={entry.package_id}
              type="button"
              className="plugins-package"
              aria-current={selected === entry.package_id ? 'true' : undefined}
              onClick={() => setSelected(entry.package_id)}
            >
              <strong>{packageTitle(entry.package_id)}</strong>
              <span>{author ? AUTHOR_LABELS[author] : entry.package_id}, {entry.versions.length} {entry.versions.length === 1 ? 'versão' : 'versões'}</span>
            </button>
          )
        })}
      </nav>
      {pkg && (
        <PluginDetails
          key={pkg.package_id}
          pkg={pkg}
          versionId={versionBySelected[pkg.package_id]}
          onSelectVersion={version => setVersionBySelected(previous => ({ ...previous, [pkg.package_id]: version }))}
        />
      )}
    </>}
  </>
}

type PluginsTab = 'led' | 'experiment'
const TAB_KEY = 'nexus.plugins.tab'

function savedTab(): PluginsTab {
  try { return window.localStorage.getItem(TAB_KEY) === 'experiment' ? 'experiment' : 'led' } catch { return 'led' }
}

const TABS: Array<{ id: PluginsTab; label: string }> = [
  { id: 'led', label: 'Plugins do LED' },
  { id: 'experiment', label: 'Experimento do TCC' },
]

export function PluginsPanel({ pluginRequest = null }: { pluginRequest?: PluginRequest | null } = {}) {
  const [tab, setTab] = useState<PluginsTab>(() => pluginRequest ? 'led' : savedTab())
  const [seenRequest, setSeenRequest] = useState(pluginRequest?.nonce ?? null)
  // Um /plugin do chat sempre abre a aba do LED, onde fica a caixa de criação.
  if (pluginRequest && pluginRequest.nonce !== seenRequest) {
    setSeenRequest(pluginRequest.nonce)
    setTab('led')
  }
  const choose = (next: PluginsTab) => {
    setTab(next)
    try { window.localStorage.setItem(TAB_KEY, next) } catch { /* opcional */ }
  }

  return (
    <main className="nx-page plugins" aria-labelledby="plugins-title">
      <div className="nx-page__inner">
        <header className="nx-page__header">
          <div>
            <h1 id="plugins-title">Plugins</h1>
            <p>O que o LED do Nexus faz. Peça um plugin em português ou escreva o seu: nada roda antes de você aprovar.</p>
          </div>
        </header>

        <div className="plugins-tabs" role="tablist" aria-label="Tipo de plugin">
          {TABS.map(item => (
            <button
              key={item.id}
              type="button"
              role="tab"
              id={`plugins-tab-${item.id}`}
              aria-selected={tab === item.id}
              aria-controls="plugins-tabpanel"
              className="plugins-tab"
              onClick={() => choose(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="plugins-tabpanel" id="plugins-tabpanel" role="tabpanel" aria-labelledby={`plugins-tab-${tab}`}>
          {tab === 'led' ? <ActionPackagesSection pluginRequest={pluginRequest} /> : <ExperimentCatalog />}
        </div>
      </div>
    </main>
  )
}
