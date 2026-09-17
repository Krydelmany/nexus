/* Browser regression checks. Install Playwright outside the repository and set
 * NODE_PATH to its node_modules; run against NEXUS_DESKTOP_URL (a dev server).
 * Only /api/plugins is replaced with fixtures; no lifecycle writes are made. */
const { chromium } = require('playwright')
const assert = require('node:assert/strict')

const pkg = (id) => ({ package_id: id, deployment: null, versions: [
  { version: '0.1.0', state: 'draft', revision: 1, last_reason: 'package-staged', assessment: null },
] })
const catalog = (ids) => ({ status: 'ok', code: 'catalog-read', message: 'Persisted only', host_availability: 'not-observed', packages: ids.map(pkg) })

async function main() {
  const browser = await chromium.launch({ headless: true })
  try {
    const page = await browser.newPage()
    let response = catalog(['zeta', 'alpha'])
    let status = 200
    let hold = null
    const errors = []
    page.on('pageerror', e => errors.push(e.message))
    await page.route('**/api/plugins', async route => {
      if (hold) return hold(route)
      await route.fulfill({ status, json: response })
    })
    await page.goto(process.env.NEXUS_DESKTOP_URL || 'http://127.0.0.1:5174')
    await page.getByRole('button', { name: 'Plugins', exact: true }).click()
    await page.getByRole('heading', { name: 'alpha', exact: true }).waitFor()
    await page.getByRole('button', { name: 'zeta 1 versão', exact: true }).click()
    const refresh = () => page.getByRole('button', { name: 'Atualizar', exact: true }).click()
    await refresh()
    await page.getByText('Consultando catálogo…').waitFor({ state: 'hidden' })
    assert.match(await page.locator('.plugins-list [aria-current]').innerText(), /zeta/)
    response = catalog(['alpha'])
    await refresh()
    await page.getByRole('heading', { name: 'alpha', exact: true }).waitFor()
    status = 503
    response = { code: 'database-busy' }
    await refresh()
    await page.getByRole('alert').waitFor()
    assert.match(await page.getByRole('alert').innerText(), /Dados desatualizados/)
    assert.equal(await page.locator('.plugin-version').count(), 1)
    status = 200
    response = {}
    await refresh()
    await page.getByText(/Resposta inválida do catálogo/).waitFor()
    status = 401
    await refresh()
    await page.getByText(/Acesso recusado/).waitFor()
    status = 200
    response = catalog([])
    await refresh()
    await page.getByRole('heading', { name: 'Nenhum pacote registrado' }).waitFor()
    // Keep an older request pending, complete a newer request, then release the old one.
    let pendingRoute
    let requested
    const pending = new Promise(resolve => { requested = resolve })
    hold = route => { pendingRoute = route; requested() }
    await refresh()
    await pending
    await page.getByText('Consultando catálogo…').waitFor()
    hold = null
    response = catalog(['newest'])
    await page.getByRole('button', { name: 'Atualizar novamente' }).click()
    await page.getByRole('heading', { name: 'newest', exact: true }).waitFor()
    await pendingRoute.fulfill({ json: catalog(['obsolete']) }).catch(() => {})
    await page.waitForTimeout(100)
    assert.equal(await page.getByRole('heading', { name: 'obsolete', exact: true }).count(), 0)
    // Verify the browser cancels an in-flight request on navigation away.
    let cancelRequested
    const cancelPending = new Promise(resolve => { cancelRequested = resolve })
    hold = route => { pendingRoute = route; cancelRequested() }
    await refresh()
    await cancelPending
    const failed = page.waitForEvent('requestfailed', { predicate: request => request.url().endsWith('/api/plugins') })
    await page.getByRole('button', { name: 'Assistente', exact: true }).click()
    await failed
    await pendingRoute.abort().catch(() => {})
    assert.equal(await page.locator('.plugins-panel').count(), 0)
    assert.deepEqual(errors, [])
    console.log('Plugins browser regressions passed: selection, refresh, empty/error/stale data, out-of-order requests, cancellation.')
  } finally {
    await browser.close()
  }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
