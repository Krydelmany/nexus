import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { RightPanel } from './RightPanel'

it('keeps device and layout controls without duplicating the skin-save flow', () => {
  const markup = renderToStaticMarkup(
    <ThemeProvider>
      <RightPanel
        pendingActions={[]}
        approveAction={vi.fn(async () => true)}
        deviceWidgets={[{
          id: 'system-1',
          type: 'system_monitor',
          label: 'Sistema',
          size: 'medium',
          cpu_percent: 28,
          ram_used_mb: 8_192,
          ram_total_mb: 16_384,
          _skin_html: '<div>skin</div>',
        }]}
        currentColumns={4}
        uiScale={1}
        clearAllWidgets={vi.fn(async () => undefined)}
        clearConfirm={false}
        connected
        onRegenerate={vi.fn()}
        updateWidgetConfig={vi.fn(async () => undefined)}
        showPreviewGrid={false}
      />
    </ThemeProvider>,
  )

  expect(markup).toContain('DISPOSITIVO')
  expect(markup).toContain('Ver dispositivo em tamanho completo')
  expect(markup).toContain('Limpar todos os widgets')
  expect(markup).not.toContain('SALVAR SKIN')
  expect(markup).not.toContain('Salvar esta skin na biblioteca')
})
