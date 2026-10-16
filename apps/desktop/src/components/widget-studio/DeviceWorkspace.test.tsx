import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import { DeviceWorkspace } from './DeviceWorkspace'

it('points an empty device at the library rail', () => {
  const markup = renderToStaticMarkup(
    <DeviceWorkspace
      widgets={[]}
      columns={4}
      uiScale={1}
      selectedWidgetId={null}
      onSelectWidget={vi.fn()}
    />,
  )

  expect(markup).toContain('Escolha um widget na biblioteca')
  expect(markup).toContain('800 × 480')
  expect(markup).toContain('Grade 4×4')
  // Sem widget selecionado o palco não vira alvo de teclado.
  expect(markup).not.toContain('Use as setas para mover')
})

it('turns the stage into a keyboard surface when a widget is selected', () => {
  const markup = renderToStaticMarkup(
    <DeviceWorkspace
      widgets={[{
        id: 'clock-1',
        type: 'clock',
        label: 'Relógio',
        size: 'medium',
        use_24h: true,
        show_seconds: false,
        show_date: true,
        gridColumn: 0,
        gridRow: 0,
      }]}
      columns={4}
      uiScale={1}
      selectedWidgetId="clock-1"
      onSelectWidget={vi.fn()}
      onMoveWidget={vi.fn()}
    />,
  )

  expect(markup).toContain('Use as setas para mover')
  expect(markup).toContain('Colunas 1–2 · linhas 1')
})
