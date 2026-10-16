import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetDetail } from './WidgetDetail'
import { WIDGET_CATALOG_ITEMS } from './widgetCatalog'
import type { SizePlans } from './useSizePlans'

// A miniatura real mede o DOM (escala 0 no render estático); o stub expõe o que ela recebe.
vi.mock('../widgets/DeviceMiniature', () => ({
  WidgetSizeMiniature: ({ widget, size, blocked }: { widget: { id: string }; size: string; blocked?: boolean }) => (
    <i data-widget={widget.id} data-size={size} data-miniature-blocked={blocked ? 'true' : undefined} />
  ),
}))

const timer = WIDGET_CATALOG_ITEMS.find(item => item.key === 'timer')!

const installedTimer: Widget = {
  id: 'timer-1',
  type: 'timer',
  label: 'Timer 25 min',
  size: 'medium',
  mode: 'countdown',
  duration: 1_500,
  remaining: 321,
  running: true,
}

function render(deviceWidgets: Widget[], plans?: SizePlans) {
  return renderToStaticMarkup(
    <ThemeProvider>
      <WidgetDetail
        item={timer}
        deviceWidgets={deviceWidgets}
        busy={false}
        plans={plans}
        onPreviewSize={vi.fn()}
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
    expect(markup).toContain('veja o espaço que cada tamanho ocupa')
    expect(markup).toContain('Adicionar ao dispositivo')
    expect(markup).toContain('padrão')
    // Sem instância: todos os tamanhos usam o exemplo do catálogo.
    expect((markup.match(/data-widget="gallery-timer"/g) ?? [])).toHaveLength(timer.sizes.length)
  })

  it('shows the live instance and marks its current size when the widget is installed', () => {
    const markup = render([installedTimer])

    expect(markup).toContain('Passe o mouse para ver o painel com aquele tamanho.')
    expect(markup).toContain('atual')
    expect(markup).toContain('Ver no painel')
    expect(markup).not.toContain('Adicionar ao dispositivo')
    // Cada tamanho recebe a instância real (estado ao vivo), não o exemplo do catálogo.
    expect((markup.match(/data-widget="timer-1"/g) ?? [])).toHaveLength(timer.sizes.length)
    expect(markup).not.toContain('gallery-timer')
    for (const size of timer.sizes) expect(markup).toContain(`data-size="${size}"`)
  })

  it('marks the sizes the Core refuses, with the reason, and does not offer them as a choice', () => {
    const markup = render([installedTimer], {
      hero: { status: 'blocked', message: 'Não cabe na grade fixa.' },
      big: { status: 'ok', widgets: [] },
    })

    expect(markup).toContain('não cabe')
    expect(markup).toContain('title="Não cabe na grade fixa."')
    expect((markup.match(/aria-disabled="true"/g) ?? [])).toHaveLength(1)
    expect((markup.match(/data-miniature-blocked="true"/g) ?? [])).toHaveLength(1)
  })

  it('ignores simulations when there is no installed instance to resize', () => {
    const markup = render([], { hero: { status: 'blocked', message: 'Não cabe na grade fixa.' } })

    expect(markup).not.toContain('não cabe')
    expect(markup).not.toContain('aria-disabled')
  })
})
