import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { SettingsPanel } from './SettingsPanel'

function render() {
  return renderToStaticMarkup(
    <ThemeProvider>
      <SettingsPanel showPreviewGrid={false} onShowPreviewGridChange={vi.fn()} />
    </ThemeProvider>,
  )
}

describe('SettingsPanel', () => {
  it('groups the screen into this computer, the device and the AI model', () => {
    const html = render()

    expect(html).toContain('Aparência deste computador')
    expect(html).toContain('>Dispositivo<')
    expect(html).toContain('Modelo de IA')
  })

  it('offers four desktop themes with exactly one selected', () => {
    const html = render()
    const themes = html.match(/class="settings-theme"/g) ?? []

    expect(themes).toHaveLength(4)
    expect(html.match(/role="radio" aria-checked="true" class="settings-theme"/g)).toHaveLength(1)
  })

  it('lets the device follow the desktop or keep its own light or dark mode', () => {
    const html = render()

    for (const label of ['Igual ao desktop', 'Claro', 'Escuro', 'Liso', 'Aurora', 'Pontos']) {
      expect(html).toContain(`${label}</button>`)
    }
    expect(html).toContain('Fundo e cores')
    expect(html).toContain('Estilo do fundo')
    // Até o Core responder, as opções do dispositivo ficam desabilitadas.
    expect(html).toMatch(/class="settings-seg__option" disabled=""|disabled="" class="settings-seg__option"/)
  })

  it('has switches for the activity light and the preview grid', () => {
    const html = render()

    expect(html).toContain('aria-label="Luz de atividade no dispositivo"')
    expect(html).toContain('aria-label="Mostrar grade na prévia do dispositivo"')
    expect(html.match(/role="switch"/g)).toHaveLength(3)
    expect(html).toContain('aria-label="Escurecer o dispositivo à noite"')
  })
})
