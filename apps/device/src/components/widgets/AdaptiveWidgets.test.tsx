import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import { WidgetRenderer } from './WidgetRenderer'

const LOW_VISION_THEME = {
  '--ui-scale': '1.3',
  '--text-primary': '#ffffff',
}

function render(widget: Widget): string {
  return renderToStaticMarkup(
    <WidgetRenderer
      widget={widget}
      layoutColumns={4}
      theme={LOW_VISION_THEME}
      onAction={vi.fn()}
    />,
  )
}

describe('native widgets under scaled accessibility profiles', () => {
  it('uses separate secondary and primary scales inside a 2×2 card', () => {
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

  it('replaces tiny Pomodoro tabs and dots with a readable session summary', () => {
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
    expect(markup).not.toContain('Pausa Longa</span>')
    expect(markup).toContain('aria-label="Iniciar Pomodoro"')
  })

  it('uses the compact media composition without dropping its controls', () => {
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
    expect(markup).toContain('aria-label="Faixa anterior"')
    expect(markup).toContain('aria-label="Reproduzir mídia"')
    expect(markup).toContain('aria-label="Próxima faixa"')
    expect(markup).toContain('50%')
  })

  it('switches dense decks to horizontal cards that fit four internal rows', () => {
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
