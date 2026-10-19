import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { DeviceWidget } from './DeviceWidget'

function render(widget: Widget): string {
  return renderToStaticMarkup(
    <DeviceWidget widget={widget} currentColumns={4} uiScale={1.3} />,
  )
}

describe('device preview under scaled accessibility profiles', () => {
  it('mirrors the plugin action panel at rest: unlit LED and its buttons', () => {
    const markup = render({ id: 'action_panel_focus-light', type: 'action_panel', plugin_id: 'focus-light', label: 'Luz de foco', size: 'large' })

    expect(markup).toContain('Luz de foco · Plugin')
    expect(markup).toContain('aria-label="LED apagado"')
    expect(markup).toContain('Iniciar')
    expect(markup).not.toContain('>action_panel<')
  })

  it('uses the same scale budget and compact weather composition as the device', () => {
    const markup = render({
      id: 'weather-1',
      type: 'weather',
      label: 'Clima',
      city: 'São Paulo',
      value: '14',
      unit: '°C',
      condition: 'clouds',
      is_day: true,
      temp_trend: 'down',
      forecast: [
        { label: 'QUA', temp: 27 },
        { label: 'QUI', temp: 20 },
        { label: 'SEX', temp: 25 },
      ],
      interval: 600,
      size: 'large',
    })

    expect(markup).toContain('data-profile-scaled="true"')
    expect(markup).toContain('--profile-ui-scale:1.3')
    expect(markup).toContain('--primary-ui-scale:1.25')
    expect(markup).toContain('--ui-scale:1.15')
    expect(markup).toContain('data-layout="scaled-compact"')
    expect(markup).toContain('SEX')
  })

  it('mirrors the readable scaled Pomodoro summary', () => {
    const markup = render({
      id: 'pomodoro-1',
      type: 'pomodoro',
      label: 'Pomodoro',
      phase: 'focus',
      remaining: 1500,
      running: false,
      sessions_completed: 1,
      total_sessions: 4,
      work_duration: 1500,
      short_break_duration: 300,
      long_break_duration: 900,
      auto_advance: false,
      size: 'large',
    })

    expect(markup).toContain('data-layout="scaled-compact"')
    expect(markup).toContain('Sessão 2/4')
    expect(markup).not.toContain('Pausa longa</span>')
  })

  it('keeps media metadata, controls and volume in the compact composition', () => {
    const action = (command: string) => ({ command })
    const markup = render({
      id: 'media-1',
      type: 'media_player',
      label: 'Mídia',
      title: 'Uma faixa com título comprido',
      artist: 'Artista',
      album: 'Álbum',
      playing: false,
      position_s: 10,
      duration_s: 180,
      volume: 50,
      actions: {
        previous: action('media.previous'),
        play_pause: action('media.play_pause'),
        next: action('media.next'),
        set_volume: action('media.set_volume'),
        seek: action('media.seek'),
      },
      size: 'large',
    })

    expect(markup).toContain('data-layout="scaled-compact"')
    expect(markup).toContain('Uma faixa com título comprido')
    expect(markup).toContain('Artista')
    expect(markup).toContain('Álbum')
    expect(markup).toContain('50%')
  })

  it('mirrors the dense four-row deck composition', () => {
    const buttons = Array.from({ length: 16 }, (_, index) => ({
      label: `Ação ${index + 1}`,
      icon: '●',
      sublabel: 'Sistema',
      action: { command: 'system.webhook', args: { name: `acao-${index + 1}` } },
    }))
    const markup = render({
      id: 'deck-1',
      type: 'button_grid',
      label: 'Ações',
      buttons,
      columns: 4,
      size: 'large',
    })

    expect(markup).toContain('data-density="dense"')
    expect(markup.match(/data-density="dense"/g)).toHaveLength(17)
    expect(markup).toContain('grid-template-rows:repeat(4, minmax(0, 1fr))')
    expect(markup).toContain('flex-direction:row')
  })
})
