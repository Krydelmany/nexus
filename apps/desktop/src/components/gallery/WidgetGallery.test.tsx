import studioStylesheet from '../widget-studio/widget-studio.css?raw'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetGallery } from './WidgetGallery'

const CATALOG_ITEM_NAMES = [
  'Timer',
  'Pomodoro',
  'Monitor do Sistema',
  'Relógio',
  'Cronômetro',
  'Clima',
  'Bateria',
  'Preço do Bitcoin',
  'Cotação do Dólar',
  'Controle de Mídia',
  'Lembrete Diário',
  'Deck de Botões',
  'Deck de Programas',
]
describe('WidgetGallery', () => {
  it('renders the library rail with one row per widget and a search field', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <WidgetGallery
          handleQuickAction={vi.fn()}
          removeWidget={vi.fn()}
          deviceWidgets={[{
            id: 'timer-1',
            type: 'timer',
            label: 'Timer 25 min',
            size: 'small',
            mode: 'countdown',
            duration: 1_500,
            remaining: 1_500,
            running: false,
          }]}
          isGenerating={false}
        />
      </ThemeProvider>,
    )

    expect(markup).toContain('class="studio-lib"')
    expect(markup).toContain('>Biblioteca</h2>')
    expect(markup).toContain('placeholder="Buscar… ex.: música, foco, clima"')
    expect([...markup.matchAll(/<h4>([^<]+)<\/h4>/g)].map(match => match[1])).toEqual(CATALOG_ITEM_NAMES)
    expect(markup.match(/<li\b/g)).toHaveLength(13)
    expect(markup).toContain('Timer 25 min')
    expect(markup).toContain('no device')
    expect(markup).not.toContain('Galeria de Widgets')
  })

  it('asks for a second click before removing an installed widget', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <WidgetGallery
          handleQuickAction={vi.fn()}
          removeWidget={vi.fn()}
          deviceWidgets={[{
            id: 'timer-1',
            type: 'timer',
            label: 'Timer 25 min',
            size: 'small',
            mode: 'countdown',
            duration: 1_500,
            remaining: 1_500,
            running: false,
          }]}
          isGenerating={false}
        />
      </ThemeProvider>,
    )

    // Estado inicial desarmado: o primeiro clique arma, o segundo confirma.
    // (O clique não é simulável aqui — os testes renderizam markup estático.)
    expect(markup).toContain('>Remover</button>')
    expect(markup).not.toContain('Confirmar remoção')
  })

  it('groups the library with collapsible sections', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <WidgetGallery
          handleQuickAction={vi.fn()}
          removeWidget={vi.fn()}
          deviceWidgets={[]}
          isGenerating={false}
        />
      </ThemeProvider>,
    )

    expect(markup).toContain('studio-lib__group')
    expect(markup).toContain('aria-expanded="true"')
    expect(markup).toContain('Essenciais')
    expect(markup).toContain('Ambiente &amp; Dados')
    expect(markup).toContain('Controles')
  })

  it('gives every filter header the same rotating chevron affordance', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <WidgetGallery
          handleQuickAction={vi.fn()}
          removeWidget={vi.fn()}
          deviceWidgets={[]}
          isGenerating={false}
        />
      </ThemeProvider>,
    )

    // Um chevron por grupo (3), aberto por padrão, no mesmo padrão do toggle de tamanhos.
    const chevrons = [...markup.matchAll(/<svg[^>]*class="studio-lib__chevron"[^>]*data-open="true"[^>]*>/g)]
    expect(chevrons).toHaveLength(3)
  })

  it('keeps inline presentation out of studio library markup', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <WidgetGallery
          handleQuickAction={vi.fn()}
          removeWidget={vi.fn()}
          deviceWidgets={[]}
          isGenerating={false}
        />
      </ThemeProvider>,
    )

    const studioTags = markup.match(/<[^>]*class="[^"]*studio-[^"]*"[^>]*>/g) ?? []
    const styledStudioTags = studioTags.filter(tag => tag.includes(' style='))

    expect(styledStudioTags).toHaveLength(0)
  })

  it('derives the library preview surface from the studio theme', () => {
    const previewRule = studioStylesheet.match(
      /\.studio-lib__preview\s*\{([^}]*)\}/s,
    )?.[1]

    expect(previewRule).toMatch(/\bbackground\s*:\s*var\(--studio-device-canvas\)\s*;/)
    expect(previewRule).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i)
  })
})
