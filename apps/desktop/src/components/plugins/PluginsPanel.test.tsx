import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CatalogPackage, PluginCatalog } from 'shared-types'
import { PluginDetails, PluginsPanel } from './PluginsPanel'
import { isPluginCatalog, newestVersionFirst, requestPluginCatalog } from './pluginCatalogApi'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { Sidebar } from '../layout/Sidebar'

const pkg: CatalogPackage = {
  package_id: 'thermal-guardian', deployment: { state: 'active', revision: 1, active_version: '0.2.0', previous_version: null, last_reason: 'deployment-activated' },
  versions: [
    { version: '0.2.0', state: 'approved', revision: 3, last_reason: 'host-approved', assessment: { status: 'passed', created_at: '2026-09-14T12:00:00Z', verification_codes: [] }, review: {
      capabilities: [{ requirement_id: 'temperature_sensor', capability: 'sensor:dht22', operation: 'read', required: true, unavailable_at_install: 'reject_installation', unavailable_at_runtime: 'safe_state_and_degrade' }],
      providers: [{ requirement_id: 'temperature_sensor', provider_binding_id: 'host-dht22', provider_api_version: '0.1.0' }],
      policy: { temperature_unit: 'Cel', temperature_valid_min: 0, temperature_valid_max: 50, sampling_min_interval_ms: 2000, freshness_ttl_ms: 5000, read_timeout_ms: 1000, temperature_threshold: 30, comparison: 'gte', actuation_min_interval_ms: 1000, actuation_timeout_ms: 1000, confirmation_required: true, safe_state_timeout_ms: 1000, safe_state_requirement_id: 'status_led', safe_state_operation: 'set', safe_state_on: false },
      widget_types: ['stat', 'text'], state_fields: ['temperature'], required_scenario_families: ['nominal'], oracle_contract_version: '0.1.0', exposed_actions: [],
      evidence: { status: 'passed', condition: 'B2', policy_origin: 'derived', package_sha256: 'a'.repeat(64), provider_binding_sha256: 'b'.repeat(64), suite_sha256: 'c'.repeat(64), pluginspec_sha256: 'd'.repeat(64), backend_sha256: 'e'.repeat(64), artifact_sha256: 'f'.repeat(64) },
    } },
    { version: '0.10.0', state: 'quarantined', revision: 2, last_reason: 'future-reason', assessment: { status: 'failed', created_at: '2026-09-14T13:00:00Z', verification_codes: ['future-check'] } },
    { version: '0.1.0', state: 'draft', revision: 1, last_reason: 'package-staged', assessment: null },
  ],
}
const catalog: PluginCatalog = { status: 'ok', code: 'catalog-read', message: 'Persisted only', host_availability: 'not-observed', packages: [pkg] }
afterEach(() => vi.unstubAllGlobals())

describe('Plugin catalog', () => {
  it('enables Plugins navigation', () => {
    const html = renderToStaticMarkup(<ThemeProvider><Sidebar active="plugins" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} /></ThemeProvider>)
    expect(html).toMatch(/<button[^>]*aria-label="Plugins"[^>]*aria-current="page"/)
    expect(html.match(/<button[^>]*aria-label="Plugins"[^>]*>/)?.[0]).not.toContain('disabled')
  })
  it('opens on the LED plugins and keeps the experiment in its own tab', () => {
    const html = renderToStaticMarkup(<PluginsPanel />)
    expect(html).toMatch(/<button[^>]*role="tab"[^>]*aria-selected="true"[^>]*>Plugins do LED<\/button>/)
    expect(html).toMatch(/<button[^>]*role="tab"[^>]*aria-selected="false"[^>]*>Experimento do TCC<\/button>/)
    expect(html).not.toContain('Thermal Guardian')
  })
  it('explains the journey of the selected version in plain Portuguese', () => {
    const html = renderToStaticMarkup(<PluginDetails pkg={pkg} />)
    for (const label of ['Thermal Guardian', 'Aprovada', '1. Contrato', '2. Pacote', '3. Avaliação', '4. Aprovação', '5. Execução', '6. Segurança',
      'Ler temperatura e umidade do sensor DHT22', 'sensor:dht22', 'LED liga quando a temperatura for ≥ 30 °C', 'Funcionamento normal',
      'Regras geradas a partir do contrato (B2)', 'Uma pessoa', 'Selecionada para rodar', 'não confirma execução atual',
      'LED desligado em até 1 s', 'Um ciclo, passo a passo', 'Não é um ciclo registrado', 'host-dht22', 'e'.repeat(12)]) expect(html).toContain(label)
  })
  it('shows a quarantined version with neutral unknown codes', () => {
    const html = renderToStaticMarkup(<PluginDetails pkg={pkg} versionId="0.10.0" />)
    for (const label of ['Em quarentena: ações estão bloqueadas', 'Bloqueado em quarentena', 'Reprovado', 'future-reason', 'future-check', 'sem tradução disponível']) expect(html).toContain(label)
  })
  it('lists versions newest first', () => {
    const html = renderToStaticMarkup(<PluginDetails pkg={pkg} />)
    expect(html.indexOf('Versão 0.10.0')).toBeLessThan(html.indexOf('Versão 0.2.0'))
    expect(html.indexOf('Versão 0.2.0')).toBeLessThan(html.indexOf('Versão 0.1.0'))
  })
  it('treats inherited object names as unknown reason codes', () => {
    const html = renderToStaticMarkup(<PluginDetails pkg={{ ...pkg, versions: [{ ...pkg.versions[0], last_reason: 'constructor' }] }} />)
    expect(html).toContain('sem tradução disponível')
    expect(html).toContain('<code>constructor</code>')
  })
  it('never fills the contract or safety rules without an approved review projection', () => {
    const html = renderToStaticMarkup(<PluginDetails pkg={{ ...pkg, deployment: null, versions: [pkg.versions[2]] }} />)
    expect(html).toContain('Não exibido para esta versão')
    expect(html).toContain('Ainda não avaliado')
    expect(html).not.toContain('LED liga quando')
    expect(html).not.toContain('LED desligado em até')
  })
  it('identifies the rollback source, destination, and reason', () => {
    const html = renderToStaticMarkup(<PluginDetails pkg={{ ...pkg, deployment: { ...pkg.deployment!, active_version: '0.2.0', previous_version: '0.10.0', last_reason: 'deployment-rolled-back' } }} />)
    expect(html).toContain('Rollback registrado: origem 0.10.0, destino 0.2.0, motivo')
    expect(html).toContain('deployment-rolled-back')
  })
  it('accepts empty catalogs and rejects malformed or incompatible snapshots', () => {
    expect(isPluginCatalog(catalog)).toBe(true)
    expect(isPluginCatalog({ ...catalog, packages: [] })).toBe(true)
    const approvedReview = pkg.versions[0].review!
    const malformedReview = { ...catalog, packages: [{ ...pkg, versions: [{ ...pkg.versions[0], review: { ...approvedReview, exposed_actions: ['execute'] } }] }] }
    expect(isPluginCatalog(malformedReview)).toBe(true)
    expect((malformedReview.packages[0].versions[0] as { review?: unknown }).review).toBeUndefined()
    for (const invalid of [null, {}, { ...catalog, host_availability: 'ready' }, { ...catalog, packages: [pkg, pkg] }, { ...catalog, packages: [{ ...pkg, versions: [{ ...pkg.versions[0], assessment: undefined }] }] }, { ...catalog, packages: [{ ...pkg, deployment: { ...pkg.deployment, active_version: '9.0.0' } }] }]) expect(isPluginCatalog(invalid)).toBe(false)
  })
  it('sorts version segments numerically', () => {
    expect([...pkg.versions].sort(newestVersionFirst).map(v => v.version)).toEqual(['0.10.0', '0.2.0', '0.1.0'])
  })
  it('explains network errors in Portuguese', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(requestPluginCatalog(new AbortController().signal)).rejects.toThrow('Confira a conexão')
  })
  it('passes cancellation and no-store to fetch', async () => {
    const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify(catalog)))
    vi.stubGlobal('fetch', fetcher)
    const controller = new AbortController()
    expect(await requestPluginCatalog(controller.signal)).toEqual(catalog)
    expect(fetcher).toHaveBeenCalledWith(expect.stringContaining('/api/plugins'), { signal: controller.signal, cache: 'no-store' })
  })
  it.each([[401, 'Acesso recusado'], [403, 'Acesso recusado'], [503, 'Armazenamento'], [500, 'conexão'], [200, 'Resposta inválida']])('explains HTTP %s failures', async (status, text) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}', { status })))
    await expect(requestPluginCatalog(new AbortController().signal)).rejects.toThrow(text)
  })
})
