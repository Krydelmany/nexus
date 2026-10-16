import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetDetail } from './WidgetDetail'
import { WIDGET_CATALOG_ITEMS } from './widgetCatalog'

// A miniatura real mede o DOM (escala 0 no render estático); o stub expõe qual widget/tamanho ela recebe.
vi.mock('../widgets/DeviceMiniature', () => ({
  WidgetMiniature: ({ widget, size }: { widget: { id: string }; size: string }) => (
    <i data-widget={widget.id} data-size={size} />
  ),
}))

const timer = WIDGET_CATALOG_ITEMS.find(item => item.key === 'timer')!

function render(deviceWidgets: Widget[]) {
  return renderToStaticMarkup(
    <ThemeProvider>
      <WidgetDetail
        item={timer}
        deviceWidgets={deviceWidgets}
        busy={false}
        onAdd={vi.fn()}
        onResize={vi.fn()}
        onShowInstance={vi.fn()}
        onClose={vi.fn()}
      />
    </ThemeProvider>,
  )
}

describe('WidgetDetail', () => {
  it('previews every supported size and offers to add when the widget is not on the device', () => {
    const markup = render([])

    expect(markup).toContain('>Timer</h2>')
    expect((markup.match(/role="radio"/g) ?? [])).toHaveLength(timer.sizes.length)
    expect(markup).toContain('Veja como fica em cada tamanho antes de adicionar.')
    expect(markup).toContain('Adicionar ao dispositivo')
    expect(markup).toContain('padrão')
    // Sem instância: todos os tamanhos usam o exemplo do catálogo.
    expect((markup.match(/data-widget="gallery-timer"/g) ?? [])).toHaveLength(timer.sizes.length)
  })

  it('shows the live instance and marks its current size when the widget is installed', () => {
    const markup = render([{
      id: 'timer-1',
      type: 'timer',
      label: 'Timer 25 min',
      size: 'medium',
      mode: 'countdown',
      duration: 1_500,
      remaining: 321,
      running: true,
    }])

    expect(markup).toContain('Cada tamanho mostra o estado atual no dispositivo.')
    expect(markup).toContain('atual')
    expect(markup).toContain('Ver no painel')
    expect(markup).not.toContain('Adicionar ao dispositivo')
    // Cada tamanho recebe a instância real (estado ao vivo), não o exemplo do catálogo.
    expect((markup.match(/data-widget="timer-1"/g) ?? [])).toHaveLength(timer.sizes.length)
    expect(markup).not.toContain('gallery-timer')
    for (const size of timer.sizes) expect(markup).toContain(`data-size="${size}"`)
  })
})
