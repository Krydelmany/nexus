import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import type { HtmlWidget } from 'shared-types'
import { HtmlConfigModal } from './HtmlConfigModal'

it('renders the HTML configuration as a semantic modal dialog', () => {
  const widget: HtmlWidget = {
    id: 'agenda',
    type: 'html',
    label: 'Agenda',
    html: '<main></main>',
    _config_schema: [{ key: 'title', label: 'Título', type: 'text' }],
  }

  const markup = renderToStaticMarkup(
    <HtmlConfigModal widget={widget} onSave={vi.fn(async () => undefined)} onClose={vi.fn()} />,
  )

  expect(markup).toContain('role="dialog"')
  expect(markup).toContain('aria-modal="true"')
  expect(markup).toContain('aria-labelledby="html-config-modal-title"')
  expect(markup).toContain('html-config-agenda-title')
  expect(markup).toContain('Fechar configuração')
})
