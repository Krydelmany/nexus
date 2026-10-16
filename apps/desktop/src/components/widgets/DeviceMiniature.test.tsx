import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import { DeviceMiniatureGrid } from './DeviceMiniature'

describe('DeviceMiniatureGrid', () => {
  it('marks the exact selected widget as an accessible target', () => {
    const widgets = [
      { id: 'media-1', type: 'media_player', label: 'Mídia', size: 'large' },
      { id: 'timer-1', type: 'timer', label: 'Timer', size: 'small' },
    ] as Widget[]
    const markup = renderToStaticMarkup(
      <DeviceMiniatureGrid
        widgets={widgets}
        columns={4}
        uiScale={1}
        selectedWidgetId="timer-1"
        confirmedWidgetId="timer-1"
        onSelectWidget={vi.fn()}
      />,
    )

    expect(markup).toContain('data-widget-id="timer-1"')
    expect(markup).toContain('aria-label="Selecionar Timer, tamanho Pequeno"')
    expect(markup.match(/aria-pressed="true"/g)).toHaveLength(1)
    expect(markup).toContain('data-confirmed="true"')
  })
})

describe('device-faithful preview', () => {
  const skinned = {
    id: 'media-1',
    type: 'media_player',
    label: 'Mídia',
    size: 'large',
    title: 'Eyjafjallajökull',
    _skin_html: '<div class="vinil">disco</div>',
  } as unknown as Widget

  it('draws a skinned widget with its skin, like the device, instead of the native mirror', () => {
    const markup = renderToStaticMarkup(<DeviceMiniatureGrid widgets={[skinned]} columns={4} uiScale={1} />)

    expect(markup).toContain('data-skin="true"')
    expect(markup).toContain('sandbox="allow-scripts"')
    // Mesmo documento do device: tokens + autoajuste anti-corte.
    expect(markup).toContain('Math.min(W / sw, H / sh, 1)')
    expect(markup).toContain('disco')
  })

  it('ignores a skin on a type the device never skins', () => {
    const timer = { id: 'timer-1', type: 'timer', label: 'Timer', size: 'small', _skin_html: '<div>x</div>' } as unknown as Widget
    const markup = renderToStaticMarkup(<DeviceMiniatureGrid widgets={[timer]} columns={4} uiScale={1} />)

    expect(markup).not.toContain('data-skin="true"')
  })

  it('keeps media and skinned cards dark when the device is in light mode', () => {
    const timer = { id: 'timer-1', type: 'timer', label: 'Timer', size: 'small' } as Widget
    const markup = renderToStaticMarkup(
      <DeviceMiniatureGrid widgets={[skinned, timer]} mode="light" columns={4} uiScale={1} />,
    )
    const cells = markup.split('data-widget-id=').slice(1)

    expect(cells[0].split('>')[0]).toContain('--surface-1')
    expect(cells[1].split('>')[0]).not.toContain('--surface-1')
  })
})
