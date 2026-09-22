import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { DEFAULT_WIDGET_SIZE, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import {
  catalogItemForWidget,
  formatWidgetSize,
  supportedSizesForWidget,
  WIDGET_CATALOG_ITEMS,
  WIDGET_SIZE_OPTIONS,
} from './widgetCatalog'

const EXPECTED_CATALOG = [
  {
    key: 'media',
    name: 'Controle de Mídia',
    action: 'media.create',
    sizes: ['small', 'medium', 'large', 'big', 'banner', 'portrait', 'hero', 'screen'],
    singleton: true,
    representative: { id: 'match-media', type: 'media_player' } as Widget,
  },
  {
    key: 'timer',
    name: 'Timer',
    action: 'timer.create',
    sizes: ['small', 'medium', 'wide', 'tall', 'large', 'big', 'banner', 'column', 'portrait', 'hero', 'screen'],
    singleton: true,
    representative: { id: 'match-timer', type: 'timer' } as Widget,
  },
  {
    key: 'pomodoro',
    name: 'Pomodoro',
    action: 'pomodoro.create',
    sizes: ['small', 'medium', 'tall', 'large', 'big', 'banner', 'column', 'portrait', 'hero', 'screen'],
    singleton: true,
    representative: { id: 'match-pomodoro', type: 'pomodoro' } as Widget,
  },
  {
    key: 'system',
    name: 'Monitor do Sistema',
    action: 'system_stats.get',
    sizes: ['small', 'medium', 'wide', 'large', 'big', 'banner', 'portrait', 'hero', 'screen'],
    singleton: true,
    representative: { id: 'match-system', type: 'system_monitor' } as Widget,
  },
  {
    key: 'weather',
    name: 'Clima',
    action: 'weather.get',
    sizes: ['small', 'medium', 'wide', 'large', 'big', 'banner', 'portrait', 'hero', 'screen'],
    singleton: false,
    representative: { id: 'match-weather', type: 'weather' } as Widget,
  },
  {
    key: 'clock',
    name: 'Relógio',
    action: 'clock.create',
    sizes: ['small', 'medium', 'wide', 'full', 'tall', 'large', 'banner', 'portrait', 'hero', 'screen'],
    singleton: true,
    representative: { id: 'match-clock', type: 'clock' } as Widget,
  },
  {
    key: 'stopwatch',
    name: 'Cronômetro',
    action: 'stopwatch.create',
    sizes: ['small', 'medium', 'wide', 'tall', 'large', 'big', 'banner', 'portrait', 'hero', 'screen'],
    singleton: true,
    representative: { id: 'match-stopwatch', type: 'stopwatch' } as Widget,
  },
  {
    key: 'battery',
    name: 'Bateria',
    action: 'battery.get',
    sizes: ['small', 'medium', 'wide', 'full', 'tall', 'large', 'banner', 'hero'],
    singleton: true,
    representative: { id: 'match-battery', type: 'battery' } as Widget,
  },
  {
    key: 'bitcoin',
    name: 'Preço do Bitcoin',
    action: 'http_monitor.create',
    sizes: ['small', 'medium', 'wide', 'full', 'large', 'big', 'banner', 'portrait', 'hero'],
    singleton: false,
    representative: { id: 'match-bitcoin', type: 'stat', label: 'Bitcoin' } as Widget,
  },
  {
    key: 'dolar',
    name: 'Cotação do Dólar',
    action: 'http_monitor.create',
    sizes: ['small', 'medium', 'wide', 'full', 'large', 'big', 'banner', 'portrait', 'hero'],
    singleton: false,
    representative: { id: 'match-dolar', type: 'stat', label: 'Dólar' } as Widget,
  },
  {
    key: 'reminder',
    name: 'Lembrete Diário',
    action: 'reminder.create',
    sizes: ['small', 'medium', 'wide', 'tall', 'large', 'big', 'banner', 'column', 'portrait', 'hero', 'screen'],
    singleton: false,
    representative: { id: 'match-reminder', type: 'reminder' } as Widget,
  },
  {
    key: 'deck',
    name: 'Deck de Botões',
    action: 'controls.deck_create',
    sizes: WIDGET_SIZE_OPTIONS,
    singleton: false,
    representative: { id: 'match-deck', type: 'button_grid' } as Widget,
  },
]

describe('widget catalog metadata', () => {
  it('preserves every operational catalog entry and representative match', () => {
    const actual = WIDGET_CATALOG_ITEMS.map((item, index) => ({
      key: item.key,
      name: item.name,
      action: `${item.quickAction.namespace}.${item.quickAction.action}`,
      sizes: item.sizes,
      singleton: item.singleton,
      matchesRepresentative: item.match(EXPECTED_CATALOG[index].representative),
    }))
    const expected = EXPECTED_CATALOG.map(item => ({
      key: item.key,
      name: item.name,
      action: item.action,
      sizes: item.sizes,
      singleton: item.singleton,
      matchesRepresentative: true,
    }))

    expect(actual).toEqual(expected)
  })

  it('shares supported sizes with the inspector', () => {
    const media = { id: 'media-1', type: 'media_player' } as Widget
    const deck = { id: 'deck-1', type: 'button_grid', buttons: [], columns: 3 } as Widget
    expect(supportedSizesForWidget(media)).toEqual(['small', 'medium', 'large', 'big', 'banner', 'portrait', 'hero', 'screen'])
    expect(supportedSizesForWidget(deck)).toEqual(WIDGET_SIZE_OPTIONS)
    expect(catalogItemForWidget(media)?.key).toBe('media')
    expect(formatWidgetSize('large')).toBe('large 2×2')
    expect(formatWidgetSize('hero')).toBe('hero 4×3')
  })

  it('offers the widget default size in every catalog entry', () => {
    for (const item of WIDGET_CATALOG_ITEMS) {
      expect(item.sizes).toContain(DEFAULT_WIDGET_SIZE[item.preview.type])
    }
  })

  it('references only known size presets', () => {
    for (const item of WIDGET_CATALOG_ITEMS) {
      for (const size of item.sizes) {
        expect(WIDGET_SIZE_DIMENSIONS[size]).toBeDefined()
      }
    }
  })

  it('falls back to the full preset set for widgets outside the catalog', () => {
    const html = { id: 'html-1', type: 'html', html: '<div />' } as Widget
    expect(supportedSizesForWidget(html)).toEqual(WIDGET_SIZE_OPTIONS)
    expect(WIDGET_SIZE_OPTIONS).toHaveLength(12)
  })
})
