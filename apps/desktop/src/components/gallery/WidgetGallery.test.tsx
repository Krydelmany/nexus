import studioStylesheet from '../widget-studio/widget-studio.css?raw'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetGallery } from './WidgetGallery'

const CATALOG_CARD_NAMES = [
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
  it('renders the deterministic catalog as an embedded studio section', () => {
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

    expect(markup).toContain('studio-catalog')
    expect(markup).toContain('>Widgets</h2>')
    expect([...markup.matchAll(/<h3>([^<]+)<\/h3>/g)].map(match => match[1])).toEqual(CATALOG_CARD_NAMES)
    expect(markup.match(/<article\b/g)).toHaveLength(13)
    expect(markup).toContain('Timer 25 min')
    expect(markup).toContain('no device')
    expect(markup).not.toContain('Galeria de Widgets')
  })

  it('keeps inline presentation out of studio catalog markup', () => {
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

  it('derives the external preview surface from the studio theme', () => {
    const previewRule = studioStylesheet.match(
      /\.widget-studio \.studio-card__preview\s*\{([^}]*)\}/s,
    )?.[1]

    expect(previewRule).toMatch(/\bbackground\s*:\s*var\(--studio-device-canvas\)\s*;/)
    expect(previewRule).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i)
  })
})
