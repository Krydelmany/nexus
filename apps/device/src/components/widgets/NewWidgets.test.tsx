import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { BatteryWidget as BatteryData, ClockWidget as ClockData, StopwatchWidget as StopwatchData } from 'shared-types'
import { BatteryWidget } from './BatteryWidget'
import { ClockWidget } from './ClockWidget'
import { StopwatchWidget } from './StopwatchWidget'

/**
 * Widgets novos (clock/stopwatch/battery): contratos de render e degradação
 * responsiva — os mesmos invariantes dos widgets nativos.
 */

const clock = (overrides: Partial<ClockData> = {}): ClockData => ({
  id: 'clock-1',
  type: 'clock',
  label: 'Relógio',
  timezone: null,
  use_24h: true,
  show_seconds: false,
  show_date: true,
  ...overrides,
})

const stopwatch = (overrides: Partial<StopwatchData> = {}): StopwatchData => ({
  id: 'sw-1',
  type: 'stopwatch',
  label: 'Cronômetro',
  running: false,
  elapsed_cs: 8342,
  laps: [],
  ...overrides,
})

const battery = (overrides: Partial<BatteryData> = {}): BatteryData => ({
  id: 'bat-1',
  type: 'battery',
  label: 'Bateria',
  present: true,
  percent: 72,
  plugged: false,
  time_left_min: 214,
  ...overrides,
})

describe('clock widget', () => {
  it('renders the time and date without repeating the widget type as a title', () => {
    const markup = renderToStaticMarkup(<ClockWidget widget={clock()} />)

    // Rótulo genérico ("Relógio") não aparece: o visual já diz o que é.
    expect(markup).not.toContain('>Relógio<')
    expect(markup).toContain(':')
  })

  it('keeps a custom label', () => {
    const markup = renderToStaticMarkup(<ClockWidget widget={clock({ label: 'Cozinha' })} />)

    expect(markup).toContain('Cozinha')
  })

  it('blinks the colon without seconds and drops it when seconds are shown', () => {
    const without = renderToStaticMarkup(<ClockWidget widget={clock({ size: 'large' })} />)
    expect(without).toContain('colon-blink')

    const withSeconds = renderToStaticMarkup(<ClockWidget widget={clock({ size: 'large', show_seconds: true })} />)
    expect(withSeconds).not.toContain('colon-blink')
  })

  it('survives an invalid timezone without throwing', () => {
    const markup = renderToStaticMarkup(<ClockWidget widget={clock({ timezone: 'Mars/Olympus', size: 'screen' })} />)
    expect(markup).toContain('--')
  })
})

describe('stopwatch widget', () => {
  it('shows the interpolated time and running state', () => {
    const markup = renderToStaticMarkup(
      <StopwatchWidget widget={stopwatch({ running: true, size: 'large' })} onAction={vi.fn()} />,
    )

    expect(markup).toContain('01:23')
    expect(markup).toContain('.42')
    expect(markup).toContain('Rodando')
    expect(markup).toContain('Pausar')
  })

  it('keeps only the toggle on a 1-row card', () => {
    const markup = renderToStaticMarkup(
      <StopwatchWidget widget={stopwatch({ size: 'small', elapsed_cs: 0 })} onAction={vi.fn()} />,
    )

    expect(markup).toContain('Iniciar')
    expect(markup).not.toContain('Zerar')
    expect(markup).not.toContain('Volta')
  })

  it('lists the most recent laps when there is height', () => {
    const markup = renderToStaticMarkup(
      <StopwatchWidget
        widget={stopwatch({ size: 'hero', laps: [{ index: 1, total_cs: 5000 }, { index: 2, total_cs: 8342 }] })}
        onAction={vi.fn()}
      />,
    )

    expect(markup).toContain('#02')
    expect(markup).toContain('2 VOLTAS')
    expect(markup).toContain('Zerar')
  })

  it('shows the last lap on a large card (bug: Volta parecia morto)', () => {
    const markup = renderToStaticMarkup(
      <StopwatchWidget
        widget={stopwatch({ size: 'large', laps: [{ index: 1, total_cs: 8342 }] })}
        onAction={vi.fn()}
      />,
    )

    expect(markup).toContain('ÚLTIMA VOLTA')
    expect(markup).toContain('1 VOLTA')
    expect(markup).toContain('Volta')
  })
})

describe('battery widget', () => {
  it('renders the empty state when the host has no battery', () => {
    const markup = renderToStaticMarkup(<BatteryWidget widget={battery({ present: false, percent: 0 })} />)

    expect(markup).toContain('Sem bateria')
    expect(markup).not.toContain('%')
  })

  it('renders level and remaining time', () => {
    const markup = renderToStaticMarkup(<BatteryWidget widget={battery({ size: 'large' })} />)

    expect(markup).toContain('72')
    expect(markup).toContain('Na bateria')
    expect(markup).toContain('3h 34min restantes')
  })

  it('flags charging and critical states', () => {
    const charging = renderToStaticMarkup(<BatteryWidget widget={battery({ plugged: true, size: 'large' })} />)
    expect(charging).toContain('Carregando')
    expect(charging).toContain('Na tomada')

    const critical = renderToStaticMarkup(<BatteryWidget widget={battery({ percent: 9, size: 'large' })} />)
    expect(critical).toContain('Crítica')
  })
})
