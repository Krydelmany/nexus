import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CatalogPackage, PluginCatalog } from 'shared-types'
import { PluginDetails } from './PluginsPanel'
import { isPluginCatalog, newestVersionFirst, requestPluginCatalog } from './pluginCatalogApi'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { Sidebar } from '../layout/Sidebar'

const pkg: CatalogPackage = {
  package_id: 'thermal-guardian', deployment: { state: 'active', revision: 1, active_version: '0.2.0', previous_version: null, last_reason: 'deployment-activated' },
  versions: [
    { version: '0.2.0', state: 'approved', revision: 3, last_reason: 'host-approved', assessment: { status: 'passed', created_at: '2026-09-14T12:00:00Z', verification_codes: [] } },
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
  it('separates Portuguese preparation and persisted execution with neutral unknown codes', () => {
    const html = renderToStaticMarkup(<PluginDetails pkg={pkg} />)
    for (const label of ['Preparação das versões', 'Estado registrado de execução', 'Aprovada', 'Em quarentena', 'Rascunho', 'Reprovada', 'Sem avaliação referenciada', 'não observada', 'não confirma execução atual', 'future-reason', 'future-check', 'sem tradução disponível']) expect(html).toContain(label)
    expect(html.indexOf('Versão 0.10.0')).toBeLessThan(html.indexOf('Versão 0.2.0'))
  })
  it('treats inherited object names as unknown reason codes', () => {
    const html = renderToStaticMarkup(<PluginDetails pkg={{ ...pkg, versions: [{ ...pkg.versions[0], last_reason: 'constructor' }] }} />)
    expect(html).toContain('sem tradução disponível')
    expect(html).toContain('<code>constructor</code>')
  })
  it('accepts empty catalogs and rejects malformed or incompatible snapshots', () => {
    expect(isPluginCatalog(catalog)).toBe(true)
    expect(isPluginCatalog({ ...catalog, packages: [] })).toBe(true)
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
