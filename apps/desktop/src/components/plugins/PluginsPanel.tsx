import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import type { CatalogPackage, PluginCatalog, PluginDeploymentState, PluginVersionState } from 'shared-types'
import { useTheme } from '../../contexts/ThemeContext'
import { Skeleton, SkeletonRegion, SkeletonText } from '../shared/Skeleton'
import { newestVersionFirst, requestPluginCatalog } from './pluginCatalogApi'
import './plugins.css'

const versionLabels: Record<PluginVersionState, string> = {
  draft: 'Rascunho', tested: 'Testada', approved: 'Aprovada', quarantined: 'Em quarentena', retired: 'Retirada',
}
const deploymentLabels: Record<PluginDeploymentState, string> = {
  active: 'Seleção ativa registrada', degraded: 'Degradado', disabled: 'Desativado', recovering: 'Em recuperação',
}
const reasons: Record<string, string> = {
  'package-staged': 'Pacote registrado para preparação.',
  'assurance-passed': 'A avaliação registrada passou nas verificações.',
  'assurance-failed': 'A avaliação registrada falhou.',
  'host-approved': 'Aprovação explícita registrada no host.',
  'host-retired': 'Versão retirada pelo operador.',
  'artifact-integrity-failed': 'A integridade do pacote falhou na verificação registrada.',
  'runtime-violation-limit': 'Limite de violações atingido; versão bloqueada.',
  'deployment-activated': 'Versão selecionada para execução.',
  'deployment-disabled': 'Seleção de execução desativada.',
  'deployment-recovered': 'Recuperação registrada pelo host.',
  'deployment-rolled-back': 'Retorno à versão anterior registrado.',
  'provider-unavailable': 'Um recurso necessário estava indisponível.',
  'safe-state-unconfirmed': 'Estado seguro não confirmado; execução e retorno bloqueados.',
  'session-interrupted': 'A sessão anterior foi interrompida.',
  'runtime-stopped': 'Parada do executor registrada.',
  'cycle-completed': 'Último ciclo registrado concluído.',
}
function Reason({ code }: { code: string }) {
  return <details><summary>{Object.hasOwn(reasons, code) ? reasons[code] : 'O backend registrou um motivo sem tradução disponível.'}</summary><code>{code}</code></details>
}
function Review({ version }: { version: CatalogPackage['versions'][number] }) {
  const review = version.review
  if (!review) return null
  const { policy, evidence } = review
  return <section className="plugin-review" aria-label={`Revisão de garantia da versão ${version.version}`}>
    <h5>Revisão de garantia</h5>
    <p>Esta é uma projeção somente de leitura da aprovação registrada; ela não autoriza execução.</p>
    <div><strong>Capacidades solicitadas</strong><ul>{review.capabilities.map(capability => <li key={capability.requirement_id}><code>{capability.capability}</code> / <code>{capability.operation}</code></li>)}</ul></div>
    <div><strong>Bindings de provider</strong><ul>{review.providers.map(provider => <li key={provider.requirement_id}><code>{provider.requirement_id}</code>: <code>{provider.provider_binding_id}</code> (API {provider.provider_api_version})</li>)}</ul></div>
    <div><strong>Política física</strong><p>Limiar: {policy.comparison} {policy.temperature_threshold} {policy.temperature_unit}; frescor: {policy.freshness_ttl_ms} ms; leitura: até {policy.read_timeout_ms} ms. Estado seguro: LED desligado ({policy.safe_state_requirement_id}/{policy.safe_state_operation} = {String(policy.safe_state_on)}), até {policy.safe_state_timeout_ms} ms.</p></div>
    <div><strong>Evidência</strong><p>{evidence.status === 'passed' ? 'Passou' : 'Falhou'}: condição {evidence.condition}, política {evidence.policy_origin}.</p>
      <dl className="plugin-review-hashes"><div><dt>Pacote</dt><dd><code>{evidence.package_sha256}</code></dd></div><div><dt>Backend</dt><dd><code>{evidence.backend_sha256}</code></dd></div><div><dt>PluginSpec</dt><dd><code>{evidence.pluginspec_sha256}</code></dd></div><div><dt>Binding</dt><dd><code>{evidence.provider_binding_sha256}</code></dd></div><div><dt>Suite</dt><dd><code>{evidence.suite_sha256}</code></dd></div><div><dt>Artefato</dt><dd><code>{evidence.artifact_sha256}</code></dd></div></dl></div>
    {version.assessment?.verification_codes.length ? <div><strong>Códigos de verificação</strong><ul>{version.assessment.verification_codes.map((code, index) => <li key={`${index}-${code}`}><code>{code}</code></li>)}</ul></div> : null}
  </section>
}
export function PluginDetails({ pkg }: { pkg: CatalogPackage }) {
  const deployment = pkg.deployment
  return <article className="plugin-detail" aria-label={`Detalhes de ${pkg.package_id}`}>
    <h2>{pkg.package_id}</h2>
    <section aria-label="Estado registrado de execução" className="plugin-execution">
      <h3>Estado registrado de execução</h3>
      <strong>{deployment ? deploymentLabels[deployment.state] : 'Sem seleção de execução registrada'}</strong>
      {deployment && <>
        <dl><div><dt>Versão ativa registrada</dt><dd>{deployment.active_version ?? 'Nenhuma'}</dd></div>
          <div><dt>Versão anterior</dt><dd>{deployment.previous_version ?? 'Nenhuma'}</dd></div></dl>
        <Reason code={deployment.last_reason} />
      </>}
      <p>Disponibilidade do executor: não observada. Este registro não confirma execução atual nem hardware online.</p>
    </section>
    <section aria-label="Preparação das versões">
      <h3>Preparação das versões</h3>
      <p>Testada indica avaliação elegível. Aprovada indica autorização registrada. A seleção para execução é independente.</p>
      {[...pkg.versions].sort(newestVersionFirst).map(v => <div className="plugin-version" key={v.version}>
        <div className="plugin-version-title"><h4>Versão {v.version}</h4><strong>{versionLabels[v.state]}</strong></div>
        <Reason code={v.last_reason} />
        {v.state === 'quarantined' && <p className="plugin-quarantine"><strong>Em quarentena: ações estão bloqueadas.</strong></p>}
        {deployment?.last_reason === 'deployment-rolled-back' && (deployment.active_version === v.version || deployment.previous_version === v.version) && <p className="plugin-rollback">Rollback registrado: origem {deployment.previous_version ?? 'desconhecida'}, destino {deployment.active_version ?? 'nenhum'}, motivo <code>{deployment.last_reason}</code>.</p>}
        <div className="plugin-assessment"><span>Avaliação registrada</span>
          {v.assessment ? <>
            <strong>{v.assessment.status === 'passed' ? 'Passou' : 'Reprovada'}</strong>
            <time dateTime={v.assessment.created_at}>{new Date(v.assessment.created_at).toLocaleString('pt-BR')}</time>
            {v.assessment.verification_codes.length > 0 ? <details><summary>Códigos de verificação ({v.assessment.verification_codes.length})</summary>
              <p>Verificações registraram restrições. Um resultado positivo da avaliação não garante elegibilidade. Códigos sem tradução estão nos detalhes técnicos.</p>
              <ul>{v.assessment.verification_codes.map((code, index) => <li key={`${index}-${code}`}><code>{code}</code></li>)}</ul>
            </details> : <span>Sem códigos de falha registrados.</span>}
          </> : <strong>Sem avaliação referenciada</strong>}
        </div>
        <Review version={v} />
      </div>)}
    </section>
  </article>
}
export function PluginsPanel() {
  const { T } = useTheme()
  const [catalog, setCatalog] = useState<PluginCatalog | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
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
  return <main className="plugins-panel" style={{ '--plugin-border': T.borderV, '--plugin-surface': T.s1,
    '--plugin-selected': T.s3, '--plugin-muted': T.t2, color: T.t1, fontFamily: T.sans } as CSSProperties}>
    <header className="plugins-header"><div><h1>Plugins</h1><p>Pacotes, avaliações e seleções registradas no Nexus.</p></div>
      <button type="button" className="nx-btn nx-btn--soft" onClick={() => void refresh()}>{loading ? 'Atualizar novamente' : 'Atualizar'}</button></header>
    <p className="plugins-query">{updatedAt ? <>Última consulta bem-sucedida: <time dateTime={updatedAt.toISOString()}>{updatedAt.toLocaleString('pt-BR')}</time></> : 'Nenhuma consulta concluída.'}</p>
    {loading && !catalog && (
      <SkeletonRegion label="Consultando catálogo">
        <div className="plugins-columns">
          <div className="plugins-list">{[0, 1, 2].map(index => <Skeleton key={index} height={52} radius={10} />)}</div>
          <div className="plugin-execution"><Skeleton width="40%" height={20} /><SkeletonText lines={3} /></div>
        </div>
      </SkeletonRegion>
    )}
    {loading && catalog && <p role="status">Atualizando o catálogo…</p>}
    {error && <div className="plugins-warning" role="alert">{catalog && <strong>Dados desatualizados. </strong>}{error}</div>}
    {catalog?.packages.length === 0 && <div className="plugin-execution"><h2>Nenhum pacote registrado</h2><p>Os pacotes preparados pela CLI aparecerão aqui após atualizar.</p></div>}
    {catalog && catalog.packages.length > 0 && <div className="plugins-columns">
      <nav aria-label="Pacotes" className="plugins-list">{catalog.packages.map(p => <button type="button" key={p.package_id}
        aria-current={selected === p.package_id ? 'true' : undefined} onClick={() => setSelected(p.package_id)}>
        <strong>{p.package_id}</strong><span>{p.versions.length} {p.versions.length === 1 ? 'versão' : 'versões'}</span>
      </button>)}</nav>
      {pkg && <PluginDetails pkg={pkg} />}
    </div>}
  </main>
}
