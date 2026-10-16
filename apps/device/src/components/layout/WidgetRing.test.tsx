import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { DeviceLayout } from 'shared-types'
import ringCss from './aura.css?raw'
import { DeviceScreen } from './DeviceScreen'

const layout = {
  columns: 2,
  rows: 4,
  widgets: [
    { id: 'media-1', type: 'text', label: 'A', content: 'um', size: 'medium', gridColumn: 0, gridRow: 0 },
    { id: 'text-2', type: 'text', label: 'B', content: 'dois', size: 'medium', gridColumn: 0, gridRow: 1 },
  ],
} as unknown as DeviceLayout

function render(activity: Parameters<typeof DeviceScreen>[0]['activity']) {
  return renderToStaticMarkup(
    <DeviceScreen
      layout={layout}
      connection="connected"
      activity={activity}
      onAction={() => {}}
      onConfigEdit={() => {}}
      onHtmlStateSave={() => {}}
    />,
  )
}

describe('widget ring', () => {
  it('rings only the widget that is receiving the skin', () => {
    const html = render({ phase: 'working', kind: 'skin', targetWidgetId: 'media-1' })

    expect(html.match(/class="widget-ring"/g)).toHaveLength(1)
    expect(html).toContain('data-phase="working"')
  })

  it('keeps the ring while it says done, so it can fade out', () => {
    expect(render({ phase: 'done', kind: 'skin', targetWidgetId: 'media-1' })).toContain('class="widget-ring" data-phase="done"')
  })

  it('does not ring anything for chat or layout activity, or when idle', () => {
    expect(render({ phase: 'working', kind: 'chat', targetWidgetId: null })).not.toContain('widget-ring')
    expect(render({ phase: 'working', kind: 'layout', targetWidgetId: null })).not.toContain('widget-ring')
    expect(render({ phase: 'idle', kind: null, targetWidgetId: null })).not.toContain('widget-ring')
  })

  it('draws only the border (masked) and never captures touch', () => {
    expect(ringCss).toMatch(/\.widget-ring\s*\{[^}]*pointer-events:\s*none/)
    expect(ringCss).toMatch(/\.widget-ring\s*\{[^}]*mask-composite/)
  })
})
