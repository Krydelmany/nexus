import type { ComponentProps } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import type { PendingWidget } from '../../types/desktop'
import { RightPanel } from './RightPanel'
import { runCoreMutation } from './coreMutationGuard'

afterEach(() => vi.unstubAllGlobals())

function stubStorage(value: string | null) {
  vi.stubGlobal('localStorage', {
    getItem: () => value,
    setItem: vi.fn(),
  })
}

const systemWidget = {
  id: 'system-1',
  type: 'system_monitor' as const,
  label: 'Sistema',
  size: 'medium' as const,
  cpu_percent: 28,
  ram_used_mb: 8_192,
  ram_total_mb: 16_384,
  _skin_html: '<div>skin</div>',
}

const dynamicAction: PendingWidget = {
  id: 'dynamic-1',
  actionName: 'Widget dinâmico',
  successMessage: 'Widget criado',
  layoutUpdate: { version: '1.0', layout: { columns: 4, widgets: [] } },
  timestamp: '2026-09-01T12:00:00.000Z',
  isDynamic: true,
  dynamicHtml: '<main>Widget</main>',
}

function renderPanel(overrides: Partial<ComponentProps<typeof RightPanel>> & { deviceConnected?: boolean } = {}) {
  return renderToStaticMarkup(
    <ThemeProvider>
      <RightPanel
        pendingActions={[]}
        approveAction={vi.fn(async () => true)}
        deviceWidgets={[systemWidget]}
        currentColumns={4}
        uiScale={1}
        clearAllWidgets={vi.fn(async () => undefined)}
        clearConfirm={false}
        connected
        deviceConnected
        onRegenerate={vi.fn()}
        updateWidgetConfig={vi.fn(async () => undefined)}
        showPreviewGrid={false}
        {...overrides}
      />
    </ThemeProvider>,
  )
}

it('keeps device and layout controls without duplicating the skin-save flow', () => {
  const markup = renderPanel()

  expect(markup).toContain('Dispositivo')
  expect(markup).toContain('Ver em tamanho completo')
  expect(markup).toContain('Limpar todos os widgets')
  // Panel-dock close glyph (frame), not a bare chevron like the width toggle.
  expect(markup).toContain('M15 3v18')
  expect(markup).toContain('m8 9 3 3-3 3')
  expect(markup).not.toContain('VISÃO GERAL')
  expect(markup).not.toContain('SALVAR SKIN')
  expect(markup).not.toContain('Salvar esta skin na biblioteca')
})

it('does not report the device online just because the server is connected', () => {
  const markup = renderPanel({ connected: true, deviceConnected: false })

  expect(markup).toContain('Servidor conectado')
  expect(markup).toContain('Dispositivo offline')
  expect(markup).not.toContain('Dispositivo online')
})

it('reports device presence only while the server is reachable', () => {
  const online = renderPanel({ connected: true, deviceConnected: true })
  expect(online).toContain('Servidor conectado')
  expect(online).toContain('Dispositivo online')

  const unavailable = renderPanel({ connected: false, deviceConnected: true })
  expect(unavailable).toContain('Servidor offline')
  expect(unavailable).toContain('Status do dispositivo indisponível')
  expect(unavailable).not.toContain('Dispositivo online')
  expect(unavailable).not.toContain('Dispositivo offline')
})

it('provides a next step in the empty preview and hides destructive cleanup', () => {
  const markup = renderPanel({ deviceWidgets: [] })

  expect(markup).toContain('0 widgets')
  expect(markup).toContain('Seu dispositivo começa aqui')
  expect(markup).toContain('Peça um widget no chat')
  expect(markup).toContain('Expandir visualização do dispositivo')
  expect(markup).not.toContain('Limpar todos os widgets')
})

it('counts the actual layout widgets with singular and plural labels', () => {
  expect(renderPanel()).toContain('1 widget')
  expect(renderPanel()).not.toContain('1 widgets')
  expect(renderPanel({ deviceWidgets: [systemWidget, { ...systemWidget, id: 'system-2' }] })).toContain('2 widgets')
})

it('preserves the destructive confirmation state', () => {
  const markup = renderPanel({ clearConfirm: true })

  expect(markup).toContain('Confirmar limpeza')
  expect(markup).not.toContain('Limpar todos os widgets')
})

it('disables Core-dependent controls and explains why while offline', () => {
  const markup = renderPanel({
    connected: false,
    clearConfirm: true,
    pendingActions: [dynamicAction],
  })

  expect(markup).toContain('Ações de layout ficam disponíveis quando o Nexus Core estiver conectado.')
  expect(markup).toMatch(/<button[^>]*disabled=""[^>]*>[^<]*(?:<svg[\s\S]*?<\/svg>)?Confirmar limpeza<\/button>/)
  expect(markup).toMatch(/<button[^>]*disabled=""[^>]*>Revisar código<\/button>/)
  expect(markup).not.toContain('role="dialog"')
})

it('collapses the whole panel into a slim rail when persisted', () => {
  stubStorage('0')
  const markup = renderPanel()

  expect(markup).toContain('Expandir painel lateral')
  expect(markup).toContain('aria-expanded="false"')
  // Collapse animates the rail width instead of snapping.
  expect(markup).toContain('width 0.3s')
  // Panel-dock open glyph on the rail.
  expect(markup).toContain('M15 3v18')
  expect(markup).toContain('m10 15-3-3 3-3')
  expect(markup).not.toContain('rp-title')
  expect(markup).not.toContain('Histórico')
  expect(markup).not.toContain('Limpar todos os widgets')
})

it('badges the collapsed rail while a dynamic review is pending', () => {
  stubStorage('0')
  const markup = renderPanel({ pendingActions: [dynamicAction] })

  expect(markup).toContain('Expandir painel lateral')
  expect(markup).toContain('1 revisão pendente')
  expect(markup).not.toContain('rp-title')
})

it('badges the collapsed rail while the device is offline', () => {
  stubStorage('0')
  const markup = renderPanel({ connected: true, deviceConnected: false })

  expect(markup).toContain('Expandir painel lateral')
  expect(markup).toContain('Dispositivo offline')
  expect(markup).not.toContain('rp-title')
})

it('keeps history collapsed by default and opens it when persisted', () => {
  const collapsed = renderPanel()

  expect(collapsed).toContain('Histórico')
  expect(collapsed).toContain('aria-expanded="false"')
  expect(collapsed).not.toContain('Nenhuma ação registrada')

  stubStorage('1')
  const opened = renderPanel()

  expect(opened).toContain('aria-expanded="true"')
  expect(opened).toContain('Nenhuma ação registrada')
})

it('prevents every queued Core mutation offline and preserves connected execution', () => {
  const mutations = ['undo', 'redo', 'clear', 'approve', 'reject', 'regenerate', 'saveConfig']
    .map(() => vi.fn())

  for (const mutation of mutations) runCoreMutation(false, mutation)
  expect(mutations.every(mutation => mutation.mock.calls.length === 0)).toBe(true)

  for (const mutation of mutations) runCoreMutation(true, mutation)
  expect(mutations.every(mutation => mutation.mock.calls.length === 1)).toBe(true)
})

it('keeps the compact preview minimal but in the device proportions', () => {
  const markup = renderPanel()

  // Minimapa (não a miniatura completa) sobre a proporção da grade do device: 800×450, 4 linhas.
  expect(markup).toContain('aspect-ratio:800 / 450')
  expect(markup).toContain('grid-template-rows:repeat(4, minmax(0, 1fr))')
  expect(markup).toContain('data-minimap-widget="system_monitor"')
  expect(markup).not.toContain('data-skin="true"')
})

it('draws empty grid cells in the compact preview only when asked', () => {
  expect(renderPanel({ showPreviewGrid: true }).match(/1px dashed/g)).toHaveLength(16)
  expect(renderPanel({ showPreviewGrid: false })).not.toContain('1px dashed')
})
