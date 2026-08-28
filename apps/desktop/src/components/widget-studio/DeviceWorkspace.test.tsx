import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import { DeviceWorkspace } from './DeviceWorkspace'

it('guides an empty device toward the catalog', () => {
  const markup = renderToStaticMarkup(
    <DeviceWorkspace
      widgets={[]}
      columns={4}
      uiScale={1}
      selectedWidgetId={null}
      onSelectWidget={vi.fn()}
      onOpenCatalog={vi.fn()}
      inspector={<p>Nenhum widget selecionado</p>}
    />,
  )

  expect(markup).toContain('Adicione seu primeiro widget')
  expect(markup).toContain('Adicionar widget')
  expect(markup).toContain('800 × 480')
  expect(markup).toContain('Grade 4×4')
  expect(markup).toContain('type="button"')
})
