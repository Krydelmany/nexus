import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { catalogItemForWidget, formatWidgetSize, supportedSizesForWidget, WIDGET_CATALOG_ITEMS } from './widgetCatalog'

const EXPECTED_CATALOG = [
  {
    key: 'media',
    name: 'Controle de Mídia',
    action: 'media.create',
    sizes: ['large'],
    singleton: true,
    representative: { id: 'match-media', type: 'media_player' } as Widget,
  },
  {
    key: 'timer',
    name: 'Timer',
    action: 'timer.create',
    sizes: ['small', 'medium', 'large'],
    singleton: true,
    representative: { id: 'match-timer', type: 'timer' } as Widget,
  },
  {
    key: 'pomodoro',
    name: 'Pomodoro',
    action: 'pomodoro.create',
    sizes: ['large'],
    singleton: true,
    representative: { id: 'match-pomodoro', type: 'pomodoro' } as Widget,
  },
  {
    key: 'system',
    name: 'Monitor do Sistema',
    action: 'system_stats.get',
    sizes: ['medium', 'large'],
    singleton: true,
    representative: { id: 'match-system', type: 'system_monitor' } as Widget,
  },
  {
    key: 'weather',
    name: 'Clima',
    action: 'weather.get',
    sizes: ['large'],
    singleton: false,
    representative: { id: 'match-weather', type: 'weather' } as Widget,
  },
  {
    key: 'bitcoin',
    name: 'Preço do Bitcoin',
    action: 'http_monitor.create',
    sizes: ['small', 'medium'],
    singleton: false,
    representative: { id: 'match-bitcoin', type: 'stat', label: 'Bitcoin' } as Widget,
  },
  {
    key: 'dolar',
    name: 'Cotação do Dólar',
    action: 'http_monitor.create',
    sizes: ['small', 'medium'],
    singleton: false,
    representative: { id: 'match-dolar', type: 'stat', label: 'Dólar' } as Widget,
  },
  {
    key: 'reminder',
    name: 'Lembrete Diário',
    action: 'reminder.create',
    sizes: ['medium', 'large'],
    singleton: false,
    representative: { id: 'match-reminder', type: 'reminder' } as Widget,
  },
  {
    key: 'deck',
    name: 'Deck de Botões',
    action: 'controls.deck_create',
    sizes: ['tall', 'large', 'full', 'screen'],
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
    expect(supportedSizesForWidget(media)).toEqual(['large'])
    expect(supportedSizesForWidget(deck)).toEqual(['tall', 'large', 'full', 'screen'])
    expect(catalogItemForWidget(media)?.key).toBe('media')
    expect(formatWidgetSize('large')).toBe('large 2×2')
  })
})
