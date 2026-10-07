import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { MediaPlayerWidget as MediaPlayerData } from 'shared-types'
import { ButtonGridWidget } from './ButtonGridWidget'
import { HtmlWidget } from './HtmlWidget'
import { MediaPlayerWidget } from './MediaPlayerWidget'
import { ReminderWidget } from './ReminderWidget'
import { SliderWidget } from './SliderWidget'
import { StatWidget } from './StatWidget'
import { SystemMonitorWidget } from './SystemMonitorWidget'
import { TextWidget } from './TextWidget'
import { TimerWidget } from './TimerWidget'
import { WeatherWidget } from './WeatherWidget'

/**
 * Gramática responsiva dos 12 presets: cada widget precisa degradar/enriquecer
 * de forma determinística — trilho calibrado no card de 1 linha, anel no de 2,
 * dados de apoio no de 3–4, estados vazios explícitos.
 */

const mediaWidget = (overrides: Partial<MediaPlayerData> = {}): MediaPlayerData => ({
  id: 'media-1',
  type: 'media_player',
  title: 'Faixa',
  artist: 'Artista',
  album: 'Álbum',
  playing: false,
  position_s: 10,
  duration_s: 180,
  volume: 50,
  actions: {
    previous: { command: 'media.previous' },
    play_pause: { command: 'media.play_pause' },
    next: { command: 'media.next' },
    set_volume: { command: 'media.set_volume' },
    seek: { command: 'media.seek' },
  },
  ...overrides,
})

describe('timer across presets', () => {
  it('uses the calibrated rail instead of a squeezed ring on a 1-row card', () => {
    const markup = renderToStaticMarkup(
      <TimerWidget
        widget={{ id: 't', type: 'timer', mode: 'countdown', duration: 60, remaining: 30, running: true, size: 'small' }}
        onAction={vi.fn()}
      />,
    )

    expect(markup).toContain('class="rail"')
    expect(markup).not.toContain('timer-arc')
    expect(markup).toContain('Rodando')
  })

  it('keeps the ring on 2-row cards and adds totals when there is height', () => {
    const large = renderToStaticMarkup(
      <TimerWidget
        widget={{ id: 't', type: 'timer', mode: 'countdown', duration: 60, remaining: 30, running: true, size: 'large' }}
        onAction={vi.fn()}
      />,
    )
    expect(large).toContain('timer-arc')
    expect(large).toContain('ring-pulse-active')
    expect(large).not.toContain('class="rail"')

    const hero = renderToStaticMarkup(
      <TimerWidget
        widget={{ id: 't', type: 'timer', mode: 'countdown', duration: 60, remaining: 30, running: false, size: 'hero' }}
        onAction={vi.fn()}
      />,
    )
    expect(hero).toContain('Total 01:00')
    expect(hero).toContain('Decorrido 00:30')
    expect(hero).toContain('Pausado')
  })
})

describe('instrument readouts', () => {
  it('swaps the stat value and keeps the unit visible', () => {
    const markup = renderToStaticMarkup(
      <StatWidget
        widget={{ id: 's', type: 'stat', label: 'Temperatura', value: '21.5', unit: '°C', last_updated: '12:00', interval: 60, size: 'medium' }}
      />,
    )

    expect(markup).toContain('readout-swap')
    expect(markup).toContain('°C')
    expect(markup).toContain('12:00')
  })

  it('shows the day scale on a roomy reminder and the due state text', () => {
    const markup = renderToStaticMarkup(
      <ReminderWidget
        widget={{ id: 'r', type: 'reminder', title: 'Remédio', time: '08:30', done: false, due: true, size: 'hero' }}
        onAction={vi.fn()}
      />,
    )

    expect(markup).toContain('Hora de fazer')
    expect(markup).toContain('08:30')
    expect(markup).toContain('00h')
    expect(markup).toContain('24h')
  })

  it('adds the drag legend only when the slider has height', () => {
    const tall = renderToStaticMarkup(
      <SliderWidget
        widget={{ id: 'sl', type: 'slider', label: 'Volume', min: 0, max: 100, value: 40, action: { command: 'x' }, size: 'column' }}
        onAction={vi.fn()}
      />,
    )
    expect(tall).toContain('Arraste para ajustar')

    const medium = renderToStaticMarkup(
      <SliderWidget
        widget={{ id: 'sl', type: 'slider', label: 'Volume', min: 0, max: 100, value: 40, action: { command: 'x' }, size: 'medium' }}
        onAction={vi.fn()}
      />,
    )
    expect(medium).not.toContain('Arraste para ajustar')
  })
})

describe('weather across presets', () => {
  it('uses the extra width of a 1-row card for an inline forecast', () => {
    const markup = renderToStaticMarkup(
      <WeatherWidget
        widget={{
          id: 'w',
          type: 'weather',
          label: 'Clima',
          city: 'São Paulo',
          value: '24',
          unit: '°C',
          condition: 'clouds',
          is_day: true,
          temp_trend: 'up',
          forecast: [
            { label: 'QUA', temp: 27 },
            { label: 'QUI', temp: 20 },
            { label: 'SEX', temp: 25 },
          ],
          interval: 600,
          size: 'full',
        }}
      />,
    )

    expect(markup).toContain('SEX')
    expect(markup).toContain('Nublado')
    expect(markup).toContain('Acima de ontem')
  })

  it('keeps the condition without inventing a city from the generic label', () => {
    const markup = renderToStaticMarkup(
      <WeatherWidget
        widget={{
          id: 'w2',
          type: 'weather',
          label: 'Clima',
          city: '',
          value: '24',
          unit: '°C',
          condition: 'rain',
          is_day: true,
          temp_trend: 'same',
          forecast: [],
          interval: 600,
          size: 'large',
        }}
      />,
    )

    expect(markup).toContain('Chuva')
    // Rótulo genérico não pode voltar como se fosse cidade.
    expect(markup).not.toContain('>Clima<')
  })

  it('scales the condition icon with the active profile (ui-scale)', () => {
    const markup = renderToStaticMarkup(
      <WeatherWidget
        widget={{
          id: 'w3',
          type: 'weather',
          label: 'Clima',
          city: 'São Paulo',
          value: '24',
          unit: '°C',
          condition: 'clouds',
          is_day: true,
          temp_trend: 'same',
          forecast: [],
          interval: 600,
          size: 'full',
        }}
      />,
    )

    // Antes o texto escalava e o ícone ficava fixo em px.
    expect(markup).toContain('calc(36px * var(--ui-scale, 1))')
  })
})

describe('empty and error states', () => {
  it('replaces an empty deck with a directive empty state', () => {
    const markup = renderToStaticMarkup(
      <ButtonGridWidget
        widget={{ id: 'deck', type: 'button_grid', label: 'Ações', buttons: [], size: 'large' }}
        onAction={vi.fn()}
        effectiveCols={2}
        layoutColumns={4}
      />,
    )

    expect(markup).toContain('Deck vazio')
    expect(markup).toContain('widget-empty')
  })

  it('replaces empty text and HTML widgets with empty states', () => {
    const text = renderToStaticMarkup(
      <TextWidget widget={{ id: 'txt', type: 'text', label: 'Notas', content: '', size: 'medium' }} />,
    )
    expect(text).toContain('Sem conteúdo')

    const html = renderToStaticMarkup(
      <HtmlWidget
        widget={{ id: 'h', type: 'html', label: 'HTML', html: '   ', size: 'medium' }}
        effectiveCols={2}
        layoutColumns={4}
      />,
    )
    expect(html).toContain('Widget vazio')
  })

  it('marks system monitor cards with no known fields', () => {
    const markup = renderToStaticMarkup(
      <SystemMonitorWidget
        widget={{
          id: 'sys',
          type: 'system_monitor',
          label: 'Sistema',
          cpu_percent: 20,
          ram_used_mb: 1024,
          ram_total_mb: 4096,
          display_fields: ['desconhecido'] as never,
          size: 'large',
        }}
        effectiveCols={2}
        layoutColumns={4}
      />,
    )
    expect(markup).toContain('Sem métricas')
  })
})

describe('media player modes', () => {
  it('turns a narrow 1-row media card into a cover transport', () => {
    const markup = renderToStaticMarkup(
      <MediaPlayerWidget
        widget={mediaWidget({ size: 'small' })}
        onAction={vi.fn()}
        effectiveCols={1}
        layoutColumns={4}
      />,
    )

    expect(markup).toContain('data-media-mode="micro"')
    expect(markup).toContain('aria-label="Reproduzir mídia"')
    expect(markup).toContain('Faixa')
  })

  it('keeps the full transport and volume on a 2-row card', () => {
    const markup = renderToStaticMarkup(
      <MediaPlayerWidget
        widget={mediaWidget({ size: 'large' })}
        onAction={vi.fn()}
        effectiveCols={2}
        layoutColumns={4}
      />,
    )

    expect(markup).toContain('data-media-mode="standard"')
    expect(markup).toContain('aria-label="Faixa anterior"')
    expect(markup).toContain('aria-label="Próxima faixa"')
    expect(markup).toContain('50%')
  })
})

describe('system monitor presets', () => {
  it('drops the history chart for a rail when the card is narrow', () => {
    const markup = renderToStaticMarkup(
      <SystemMonitorWidget
        widget={{
          id: 'sys-1',
          type: 'system_monitor',
          label: 'Sistema',
          cpu_percent: 42,
          ram_used_mb: 2048,
          ram_total_mb: 4096,
          size: 'small',
        }}
        effectiveCols={1}
        layoutColumns={4}
      />,
    )

    expect(markup).toContain('class="rail"')
    expect(markup).not.toContain('sysgrad')
  })

  it('keeps the RAM meter and NET readout on a 2-row card', () => {
    const markup = renderToStaticMarkup(
      <SystemMonitorWidget
        widget={{
          id: 'sys-2',
          type: 'system_monitor',
          label: 'Sistema',
          cpu_percent: 42,
          ram_used_mb: 2048,
          ram_total_mb: 4096,
          net_sent_mb: 1,
          net_recv_mb: 2,
          size: 'large',
        }}
        effectiveCols={2}
        layoutColumns={4}
      />,
    )

    expect(markup).toContain('bar-meter')
    expect(markup).toContain('RAM')
    expect(markup).toContain('NET')
    // Com uma única amostra o painel já desenha a linha tracejada do nível atual.
    expect(markup).toContain('sysgrad')
  })

  it('ticks the main number when the value updates', () => {
    const markup = renderToStaticMarkup(
      <SystemMonitorWidget
        widget={{
          id: 'sys-3',
          type: 'system_monitor',
          label: 'Sistema',
          cpu_percent: 42,
          ram_used_mb: 1024,
          ram_total_mb: 4096,
          size: 'large',
        }}
        effectiveCols={2}
        layoutColumns={4}
      />,
    )

    // O número é custom (não usa Readout) — o pulso vem do keyframe valueTick.
    expect(markup).toContain('valueTick')
  })
})
