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
    // Rótulo fixo: o estado vai em aria-expanded, para o botão não mudar de largura no clique.
    expect(markup).toContain('aria-expanded="true"')
    expect(markup).not.toContain('Ocultar biblioteca</button>')
    expect(markup).not.toContain('aria-label="Mais ações"')
    // Sem dispositivo: aviso calmo em texto, sem selo/ponto de status.
    expect(markup).toContain('Dispositivo não conectado')
  })

  it('shows no device badge when the device is connected', () => {
    const markup = renderStudio({ deviceConnected: true })

    expect(markup).not.toContain('Dispositivo não conectado')
    expect(markup).not.toContain('widget-studio__presence')
  })

  it('mirrors the assistant: undo, redo and clear live below the stage', () => {
    const markup = renderStudio()

    expect(markup).toContain('aria-label="Ações do painel"')
    expect(markup).toContain('>Desfazer</button>')
    expect(markup).toContain('>Refazer</button>')
    // Sem menu: o limpar aparece direto na barra (desabilitado sem widgets).
    expect(markup).toContain('>Limpar painel</button>')
  })

  it('keeps every stage action in one toolbar above the stage, with clear after the phone QR', () => {
    const markup = renderStudio()

    const toolbar = markup.indexOf('widget-studio__stage-toolbar')
    const stage = markup.indexOf('id="studio-device-stage"')
    const qr = markup.indexOf('Abrir no celular')
    const clear = markup.indexOf('Limpar painel')

    expect(toolbar).toBeGreaterThan(-1)
    expect(markup.indexOf('Desfazer')).toBeGreaterThan(toolbar)
    expect(qr).toBeGreaterThan(markup.indexOf('Refazer'))
    expect(clear).toBeGreaterThan(qr)
    expect(clear).toBeLessThan(stage)
    expect(markup).not.toContain('widget-studio__stage-footer')
    expect(markup).not.toContain('Sincronizado')
  })

  it('gives the top bar actions recognizable icons instead of bare text pills', () => {
    const markup = renderStudio()

    // Biblioteca + desfazer/refazer carregam um ícone decorativo antes do rótulo.
    expect(markup).toMatch(/<button[^>]*>[\s\S]*?<svg[^>]*aria-hidden="true"[^>]*>[\s\S]*?<\/svg>Biblioteca<\/button>/)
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
    expect(markup).toContain('Ver todas as skins')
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
    expect(markup).toContain('Colunas 1–2 · linhas 1')
  })
})
