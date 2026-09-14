import { createRef } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import type { SkinMeta } from './widgetStudioState'
import { SkinDetailDialog } from './SkinDetailDialog'

it('exposes an accessible labelled skin detail dialog', () => {
  const skin: SkinMeta = {
    id: 'skin-1',
    name: 'Terminal Vivo',
    widget_type: 'media_player',
    created_at: '2026-08-26',
    html_length: 120,
    description: 'Prompt de referência do visual.',
  }
  const markup = renderToStaticMarkup(
    <SkinDetailDialog
      open
      skin={skin}
      html="<div>preview</div>"
      onRetry={vi.fn()}
      onClose={vi.fn()}
      returnFocusRef={createRef<HTMLButtonElement>()}
    />,
  )

  expect(markup).toContain('role="dialog"')
  expect(markup).toContain('aria-modal="true"')
  expect(markup).toContain('aria-labelledby="skin-detail-title"')
  expect(markup).toContain('Terminal Vivo')
  expect(markup).toContain('Prompt de referência do visual.')
  expect(markup).toContain('Fechar detalhes')
})
