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
    expect(markup).toContain('aria-label="Selecionar Timer, timer, tamanho small"')
    expect(markup.match(/aria-pressed="true"/g)).toHaveLength(1)
    expect(markup).toContain('data-confirmed="true"')
  })
})
