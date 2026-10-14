import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetStudio } from './WidgetStudio'

const baseProps = {
  connected: true,
  deviceWidgets: [] as Widget[],
  currentColumns: 4,
  uiScale: 1,
  isGenerating: false,
  handleQuickAction: vi.fn(),
  removeWidget: vi.fn(),
  resizeWidget: vi.fn(),
} as const

function renderStudio(overrides: Partial<Parameters<typeof WidgetStudio>[0]> = {}) {
  return renderToStaticMarkup(
    <ThemeProvider>
      <WidgetStudio {...baseProps} {...overrides} />
    </ThemeProvider>,
  )
}

describe('WidgetStudio shell', () => {
  it('opens as a single workbench with library, stage and inspector side by side', () => {
    const markup = renderStudio()

    expect(markup).toContain('Estúdio de Widgets')
    // As três colunas da mesa, com o palco sempre visível.
    expect(markup).toContain('aria-label="Biblioteca do estúdio"')
    expect(markup).toContain('aria-label="Palco do device"')
    expect(markup).toContain('aria-label="Inspetor do widget"')
    expect(markup).toContain('class="widget-studio__desk"')
  })

  it('switches between the widget catalog and the skin library in the left rail', () => {
    const markup = renderStudio()

    // A rail esquerda é uma única biblioteca com duas abas.
    expect(markup).toContain('role="tablist"')
    expect(markup).toContain('role="tabpanel"')
    expect(markup).toContain('aria-label="Seção da biblioteca"')
    expect(markup).toContain('>Widgets</button>')
    expect(markup).toContain('>Skins</button>')

    // Widgets é a aba inicial: o catálogo aparece, a biblioteca de skins não.
    expect(markup).toContain('aria-labelledby="studio-library-title"')
    expect(markup).not.toContain('aria-label="Alvo da skin"')
  })

  it('keeps history and device status in the top bar', () => {
    const markup = renderStudio()

    // O ⋯ saiu: biblioteca, presença e QR ficam no topo; o resto foi para baixo do palco.
    expect(markup).toContain('aria-controls="studio-library"')
    expect(markup).toContain('Ocultar biblioteca')
    expect(markup).not.toContain('aria-label="Mais ações"')
    expect(markup).toContain('Device offline')
  })

  it('mirrors the assistant: undo, redo and clear live below the stage', () => {
    const markup = renderStudio()

    expect(markup).toContain('aria-label="Ações do painel"')
    expect(markup).toContain('>Desfazer</button>')
    expect(markup).toContain('>Refazer</button>')
    // Sem menu: o limpar aparece direto na barra (desabilitado sem widgets).
    expect(markup).toContain('>Limpar painel</button>')
  })

  it('gives the top bar actions recognizable icons instead of bare text pills', () => {
    const markup = renderStudio()

    // Biblioteca + desfazer/refazer carregam um ícone decorativo antes do rótulo.
    expect(markup).toMatch(/<button[^>]*>[\s\S]*?<svg[^>]*aria-hidden="true"[^>]*>[\s\S]*?<\/svg>Ocultar biblioteca<\/button>/)
    expect(markup).toMatch(/<button[^>]*>[\s\S]*?<svg[^>]*aria-hidden="true"[^>]*>[\s\S]*?<\/svg>Desfazer<\/button>/)
    expect(markup).toMatch(/<button[^>]*>[\s\S]*?<svg[^>]*aria-hidden="true"[^>]*>[\s\S]*?<\/svg>Refazer<\/button>/)
  })

  it('mounts the selected instance inspector with canonical size controls', () => {
    const markup = renderStudio({
      deviceWidgets: [{
        id: 'media-1',
        type: 'media_player',
        label: 'Mídia principal',
        size: 'large',
        title: 'Midnight City',
        artist: 'M83',
        album: 'Hurry Up, We\'re Dreaming',
        playing: true,
        position_s: 94,
        duration_s: 243,
        volume: 40,
        actions: {
          play_pause: { command: 'media.play_pause' },
          next: { command: 'media.next' },
          previous: { command: 'media.previous' },
          set_volume: { command: 'media.set_volume' },
          seek: { command: 'media.seek' },
        },
      }],
    })

    expect(markup).toContain('Mídia principal')
    expect(markup).toContain('Grande 2×2')
    // O acesso às skins vive no inspetor; a biblioteca abre a partir dele.
    expect(markup).toContain('Abrir biblioteca de skins')
    expect(markup).not.toContain('Os controles desta instância aparecem aqui.')
  })

  // Regressão real: o palco emitia o widget inteiro para onSelectWidget, e o
  // estado (que guarda ids) ficava com um objeto — a seleção caía sempre no
  // primeiro widget. O contrato agora é id (tipado em DeviceMiniatureGrid) e o
  // palco anuncia o id no rótulo acessível de cada célula.
  it('starts with the first widget selected and its position on the ruler', () => {
    const markup = renderStudio({
      deviceWidgets: [
        {
          id: 'clock-1',
          type: 'clock',
          label: 'Relógio',
          size: 'medium',
          use_24h: true,
          show_seconds: false,
          show_date: true,
          gridColumn: 0,
          gridRow: 0,
        },
        {
          id: 'battery-1',
          type: 'battery',
          label: 'Bateria',
          size: 'small',
          present: false,
          percent: 55,
          plugged: false,
          gridColumn: 2,
          gridRow: 2,
        },
      ],
    })

    // O palco entra já com o primeiro widget selecionado e a régua na posição dele.
    expect(markup).toContain('Relógio selecionado')
    expect(markup).toContain('C1–2 · L1–1 · 2×1')
  })
})
