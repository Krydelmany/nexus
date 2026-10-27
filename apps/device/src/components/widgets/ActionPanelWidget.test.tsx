import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import type { ActionPackageSnapshot, ActionPanelWidget as ActionPanelData } from 'shared-types'
import { ActionPackagesProvider } from '../../hooks/actionPackages'
import { ActionPanelWidget } from './ActionPanelWidget'

const widget: ActionPanelData = {
  id: 'action_panel_focus-light',
  type: 'action_panel',
  plugin_id: 'focus-light',
  label: 'Luz de foco',
}

const snapshot = (overrides: Partial<ActionPackageSnapshot> = {}): ActionPackageSnapshot => ({
  status: 'ok',
  event_seq: 1,
  trace: [],
  plugin_id: 'focus-light',
  plugin_version: '0.1.0',
  package_sha256: '0'.repeat(64),
  origin: { author: 'human' },
  state: { active: false, remaining_s: 0, blinks_left: 0 },
  fault: null,
  owns_led: true,
  listens_to: [],
  actions: [
    { action_id: 'start_focus', label: 'Iniciar foco', params: [{ name: 'minutes', type: 'integer', min: 1, max: 60, default: 25 }] },
    { action_id: 'stop_focus', label: 'Parar', params: [] },
  ],
  circuit: { kind: 'fake', pin: 'GPIO17', board_pin: 11, led_on: false },
  ...overrides,
})

function render(value: ActionPackageSnapshot | null) {
  return renderToStaticMarkup(
    <ActionPackagesProvider value={{ packages: value ? { 'focus-light': value } : {}, press: () => {}, reset: () => {} }}>
      <ActionPanelWidget widget={widget} />
    </ActionPackagesProvider>,
  )
}

describe('ActionPanelWidget', () => {
  it('says when the running code was written by the AI (and approved)', () => {
    const human = render(snapshot())
    const llm = render(snapshot({ origin: { author: 'llm', model: 'm', run_id: 'focus-light-x', approved_at: '2026-10-19T12:00:00+00:00' } }))

    expect(human).not.toContain('código da IA')
    expect(llm).toContain('Simulado · pino 11 · código da IA')
  })

  it('mirrors the LED the host wrote, not the plugin state', () => {
    const lit = render(snapshot({ state: { active: false, remaining_s: 0, blinks_left: 3 }, circuit: { kind: 'fake', pin: 'GPIO17', board_pin: 11, led_on: true } }))
    expect(lit).toContain('aria-label="LED aceso"')

    const off = render(snapshot())
    expect(off).toContain('aria-label="LED apagado"')
    expect(off).toContain('Simulado · pino 11')
  })

  it('shows the chosen duration before starting and the countdown while focused', () => {
    expect(render(snapshot())).toContain('25:00')
    expect(render(snapshot({ state: { active: true, remaining_s: 90, blinks_left: 0 }, circuit: { kind: 'fake', pin: 'GPIO17', board_pin: 11, led_on: true } }))).toContain('01:30')
  })

  it('renders the actions from the contract', () => {
    const html = render(snapshot())
    expect(html).toContain('Iniciar foco')
    expect(html).toContain('Parar')
  })

  it('explains a host block in plain words and offers only reset', () => {
    const html = render(snapshot({ status: 'error', fault: 'capability-denied' }))
    expect(html).toContain('pediu uma peça que não tem permissão')
    expect(html).toContain('Reiniciar plugin')
    expect(html).not.toContain('Iniciar foco')
  })

  it('marks an unconfirmed write as unknown', () => {
    const html = render(snapshot({ fault: 'led-unconfirmed', circuit: { kind: 'fake', pin: 'GPIO17', board_pin: 11, led_on: null } }))
    expect(html).toContain('aria-label="LED sem confirmação"')
  })

  it('says when the plugin is not installed', () => {
    expect(render(null)).toContain('Plugin indisponível')
  })

  it('runs nothing without the LED and says where to hand it over', () => {
    const html = render(snapshot({ owns_led: false }))

    expect(html).toContain('O LED está com outro plugin')
    expect(html).toContain('sem o LED')
    expect(html).not.toContain('Iniciar foco')
  })

  it('a plugin that follows the media shows the LED, not buttons', () => {
    const html = render(snapshot({
      actions: [], listens_to: ['media'], state: { paused: true },
      circuit: { kind: 'gpio', pin: 'GPIO17', board_pin: 11, led_on: true },
    }))

    expect(html).toContain('LED aceso. Este plugin segue o widget de Mídia.')
    expect(html).toContain('Aceso')
    expect(html).toContain('LED real · pino 11')
  })
})
