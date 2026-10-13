import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { DEFAULT_WIDGET_SIZE, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import {
  catalogItemForWidget,
  CATALOG_GROUP_META,
  formatWidgetSize,
  matchesCatalogQuery,
  normalizeSearchText,
  supportedSizesForWidget,
  WIDGET_CATALOG_ITEMS,
  WIDGET_SIZE_OPTIONS,
} from './widgetCatalog'

const EXPECTED_CATALOG = [
  {
    key: 'media',
    name: 'Controle de Mídia',
    action: 'media.create',
    sizes: ['small', 'medium', 'large', 'banner', 'portrait', 'hero'],
    singleton: true,
    representative: { id: 'match-media', type: 'media_player' } as Widget,
  },
  {
    key: 'timer',
    name: 'Timer',
    action: 'timer.create',
    sizes: ['small', 'medium', 'large', 'wide', 'big', 'hero'],
    singleton: true,
    representative: { id: 'match-timer', type: 'timer' } as Widget,
  },
  {
    key: 'pomodoro',
    name: 'Pomodoro',
    action: 'pomodoro.create',
    sizes: ['small', 'medium', 'large', 'big', 'banner', 'hero'],
    singleton: true,
    representative: { id: 'match-pomodoro', type: 'pomodoro' } as Widget,
  },
  {
    key: 'system',
    name: 'Monitor do Sistema',
    action: 'system_stats.get',
    sizes: ['small', 'medium', 'large', 'wide', 'big', 'hero'],
    singleton: true,
    representative: { id: 'match-system', type: 'system_monitor' } as Widget,
  },
  {
    key: 'weather',
    name: 'Clima',
    action: 'weather.get',
    sizes: ['small', 'medium', 'large', 'banner', 'hero'],
    singleton: false,
    representative: { id: 'match-weather', type: 'weather' } as Widget,
  },
  {
    key: 'clock',
    name: 'Relógio',
    action: 'clock.create',
    sizes: ['small', 'medium', 'large', 'wide', 'screen'],
    singleton: true,
    representative: { id: 'match-clock', type: 'clock' } as Widget,
  },
  {
    key: 'stopwatch',
    name: 'Cronômetro',
    action: 'stopwatch.create',
    sizes: ['small', 'medium', 'large', 'hero'],
    singleton: true,
    representative: { id: 'match-stopwatch', type: 'stopwatch' } as Widget,
  },
  {
    key: 'battery',
    name: 'Bateria',
    action: 'battery.get',
    sizes: ['small', 'medium', 'large', 'wide'],
    singleton: true,
    representative: { id: 'match-battery', type: 'battery' } as Widget,
  },
  {
    key: 'bitcoin',
    name: 'Preço do Bitcoin',
    action: 'http_monitor.create',
    sizes: ['small', 'medium', 'large', 'wide', 'big', 'banner'],
    singleton: false,
    representative: { id: 'match-bitcoin', type: 'stat', label: 'Bitcoin' } as Widget,
  },
  {
    key: 'dolar',
    name: 'Cotação do Dólar',
    action: 'http_monitor.create',
    sizes: ['small', 'medium', 'large', 'wide', 'big', 'banner'],
    singleton: false,
    representative: { id: 'match-dolar', type: 'stat', label: 'Dólar' } as Widget,
  },
  {
    key: 'reminder',
    name: 'Lembrete Diário',
    action: 'reminder.create',
    sizes: ['small', 'medium', 'large', 'tall', 'column', 'portrait'],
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
    expect(supportedSizesForWidget(media)).toEqual(['small', 'medium', 'large', 'banner', 'portrait', 'hero'])
    expect(supportedSizesForWidget(deck)).toEqual(WIDGET_SIZE_OPTIONS)
    expect(catalogItemForWidget(media)?.key).toBe('media')
    expect(formatWidgetSize('large')).toBe('Grande 2×2')
    expect(formatWidgetSize('hero')).toBe('Destaque 4×3')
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

describe('catalog search for laypeople', () => {
  const byKey = (key: string) => WIDGET_CATALOG_ITEMS.find(item => item.key === key)!
  const groupOf = (key: string) => CATALOG_GROUP_META[byKey(key).group].label

  it('normalizes accents, case and whitespace', () => {
    expect(normalizeSearchText('  CRONÔMETRO ')).toBe('cronometro')
    expect(normalizeSearchText('MÚSICA')).toBe('musica')
  })

  it('finds widgets by everyday synonyms, not just technical names', () => {
    expect(matchesCatalogQuery(byKey('media'), groupOf('media'), 'musica')).toBe(true)
    expect(matchesCatalogQuery(byKey('pomodoro'), groupOf('pomodoro'), 'foco')).toBe(true)
    expect(matchesCatalogQuery(byKey('weather'), groupOf('weather'), 'temperatura')).toBe(true)
    expect(matchesCatalogQuery(byKey('clock'), groupOf('clock'), 'hora')).toBe(true)
    expect(matchesCatalogQuery(byKey('reminder'), groupOf('reminder'), 'beber agua')).toBe(true)
  })

  it('ignores accents on both sides of the query', () => {
    expect(matchesCatalogQuery(byKey('stopwatch'), groupOf('stopwatch'), 'cronometro')).toBe(true)
    expect(matchesCatalogQuery(byKey('dolar'), groupOf('dolar'), 'câmbio')).toBe(true)
  })

  it('refines with multiple terms (AND) and matches empty query to everything', () => {
    expect(matchesCatalogQuery(byKey('pomodoro'), groupOf('pomodoro'), 'foco pausa')).toBe(true)
    expect(matchesCatalogQuery(byKey('timer'), groupOf('timer'), 'foco pausa')).toBe(false)
    for (const item of WIDGET_CATALOG_ITEMS) {
      expect(matchesCatalogQuery(item, CATALOG_GROUP_META[item.group].label, '   ')).toBe(true)
    }
  })

  it('gives every entry at least one keyword so new items stay searchable', () => {
    for (const item of WIDGET_CATALOG_ITEMS) {
      expect(item.keywords.length).toBeGreaterThan(0)
    }
  })
})
