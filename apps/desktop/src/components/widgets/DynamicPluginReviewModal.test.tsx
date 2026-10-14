import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import type { PendingWidget } from '../../types/desktop'
import { DynamicPluginReviewModal } from './DynamicPluginReviewModal'

function action(overrides: Partial<PendingWidget> = {}): PendingWidget {
  return {
    id: 'agenda',
    actionName: 'ai_dynamic_create',
    successMessage: 'Widget criado',
    layoutUpdate: { version: '1', layout: { columns: 4, widgets: [] } },
    timestamp: '2026-10-07T00:00:00.000Z',
    dynamicCode: 'def render():\n    return {}',
    astAnalysis: { ast_precheck: true, restricted_python: true },
    ...overrides,
  }
}

it('renders the plugin review as a semantic modal dialog', () => {
  const markup = renderToStaticMarkup(
    <DynamicPluginReviewModal
      action={action()}
      onApprove={vi.fn()}
      onReject={vi.fn()}
      onRegenerate={vi.fn()}
    />,
  )

  expect(markup).toContain('role="dialog"')
  expect(markup).toContain('aria-modal="true"')
  expect(markup).toContain('aria-labelledby="dynamic-plugin-review-title"')
  expect(markup).toContain('id="dynamic-plugin-review-title"')
  expect(markup).toContain('aria-label="Fechar revisão"')
})

it('renders the HTML variant with the same dialog contract', () => {
  const markup = renderToStaticMarkup(
    <DynamicPluginReviewModal
      action={action({ dynamicHtml: '<main></main>', dynamicCode: undefined, astAnalysis: undefined })}
      onApprove={vi.fn()}
      onReject={vi.fn()}
      onRegenerate={vi.fn()}
    />,
  )

  expect(markup).toContain('role="dialog"')
  expect(markup).toContain('Revisão de Widget HTML')
})
