import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetStudio } from './WidgetStudio'

describe('WidgetStudio shell', () => {
  it('opens as one three-mode studio with the device selected', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <WidgetStudio
          connected
          deviceWidgets={[]}
          currentColumns={4}
          uiScale={1}
          isGenerating={false}
          handleQuickAction={vi.fn()}
          removeWidget={vi.fn()}
          resizeWidget={vi.fn()}
        />
      </ThemeProvider>,
    )

    expect(markup).toContain('Seu device, por inteiro')
    expect(markup).toContain('role="tablist"')
    expect(markup).toContain('>Layout</button>')
    expect(markup).toContain('>Widgets</button>')
    expect(markup).toContain('>Skins</button>')
    expect(markup).toContain('Core online')
    expect(markup).toContain('Pi offline')
    expect(markup).toContain('aria-selected="true"')
  })

  it('selects the device tab specifically and pairs every tab with the active panel', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <WidgetStudio
          connected
          deviceWidgets={[]}
          currentColumns={4}
          uiScale={1}
          isGenerating={false}
          handleQuickAction={vi.fn()}
          removeWidget={vi.fn()}
          resizeWidget={vi.fn()}
        />
      </ThemeProvider>,
    )

    const openingTagContaining = (tagName: string, marker: string) => {
      const markerIndex = markup.indexOf(marker)
      const start = markup.lastIndexOf(`<${tagName}`, markerIndex)
      const end = markup.indexOf('>', markerIndex)
      return markup.slice(start, end + 1)
    }

    const deviceTab = openingTagContaining('button', '>Layout</button>')
    const catalogTab = openingTagContaining('button', '>Widgets</button>')
    const skinsTab = openingTagContaining('button', '>Skins</button>')
    const activePanel = openingTagContaining('section', 'role="tabpanel"')

    expect(deviceTab).toContain('id="studio-tab-device"')
    expect(deviceTab).toContain('role="tab"')
    expect(deviceTab).toContain('aria-selected="true"')
    expect(deviceTab).toContain('aria-controls="studio-panel-device"')
    expect(deviceTab).toContain('tabindex="0"')

    expect(catalogTab).toContain('id="studio-tab-catalog"')
    expect(catalogTab).toContain('aria-selected="false"')
    expect(catalogTab).not.toContain('aria-controls=')
    expect(catalogTab).toContain('tabindex="-1"')

    expect(skinsTab).toContain('id="studio-tab-skins"')
    expect(skinsTab).toContain('aria-selected="false"')
    expect(skinsTab).not.toContain('aria-controls=')
    expect(skinsTab).toContain('tabindex="-1"')

    expect(activePanel).toContain('id="studio-panel-device"')
    expect(activePanel).toContain('aria-labelledby="studio-tab-device"')
  })

  it('mounts the selected instance inspector with canonical size controls', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <WidgetStudio
          connected
          deviceWidgets={[{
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
          }]}
          currentColumns={4}
          uiScale={1}
          isGenerating={false}
          handleQuickAction={vi.fn()}
          removeWidget={vi.fn()}
          resizeWidget={vi.fn()}
        />
      </ThemeProvider>,
    )

    expect(markup).toContain('Mídia principal')
    expect(markup).toContain('large 2×2')
    expect(markup).toContain('Ver skins compatíveis')
    expect(markup).not.toContain('Os controles desta instância aparecem aqui.')
  })
})
