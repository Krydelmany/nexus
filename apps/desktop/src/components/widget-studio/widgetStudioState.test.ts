import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import {
  awaitSocketConfirmedResize,
  awaitSocketConfirmedLayout,
  confirmationStep,
  createLayoutConfirmationManager,
  createResizeConfirmationManager,
  filterSkins,
  isSkinnableWidget,
  layoutConfirmsWidgetSize,
  layoutRevision,
  reconcileSelectedWidgetId,
  resolveSkinsTarget,
  type SkinMeta,
} from './widgetStudioState'

afterEach(() => vi.useRealTimers())

const media = { id: 'media-1', type: 'media_player', label: 'Mídia', size: 'large' } as Widget
const timer = { id: 'timer-1', type: 'timer', label: 'Timer', size: 'small' } as Widget
const skins: SkinMeta[] = [
  { id: 'skin-media', name: 'Terminal', widget_type: 'media_player', created_at: '2026-08-26T12:00:00Z', html_length: 120 },
  { id: 'skin-deck', name: 'Madeira', widget_type: 'button_grid', created_at: '2026-08-26T12:00:00Z', html_length: 140 },
]

describe('widget studio state', () => {
  it('keeps a valid selection and falls back to the first remaining widget', () => {
    expect(reconcileSelectedWidgetId('timer-1', [media, timer])).toBe('timer-1')
    expect(reconcileSelectedWidgetId('missing', [media, timer])).toBe('media-1')
    expect(reconcileSelectedWidgetId(null, [])).toBeNull()
  })

  it('filters by the explicit target without hiding the full library', () => {
    expect(filterSkins(skins, media, 'compatible').map(skin => skin.id)).toEqual(['skin-media'])
    expect(filterSkins(skins, media, 'all')).toEqual(skins)
    expect(filterSkins(skins, null, 'compatible')).toEqual(skins)
  })

  it('keeps the skin boundary explicit', () => {
    expect(isSkinnableWidget(media)).toBe(true)
    expect(isSkinnableWidget(timer)).toBe(false)
  })

  it('confirms resize only from a matching layout update', () => {
    expect(layoutConfirmsWidgetSize([media], 'media-1', 'large')).toBe(true)
    expect(layoutConfirmsWidgetSize([media], 'media-1', 'small')).toBe(false)
    expect(layoutConfirmsWidgetSize([media], 'missing', 'large')).toBe(false)
  })

  it('confirms a direct mutation only when its socket snapshot matches', async () => {
    const manager = createLayoutConfirmationManager()
    const pending = manager.begin('move:media-1', (widgets, columns) => (
      columns === 2 && widgets.some(widget => widget.id === 'media-1' && widget.gridRow === 1)
    ))
    if (!pending) throw new Error('Expected movement to start')

    const lifecycle = awaitSocketConfirmedLayout(manager, pending, Promise.resolve('confirmed'))
    manager.confirm([{ ...media, gridRow: 0 }], 2)
    manager.confirm([{ ...media, gridRow: 1 }], 2)

    await expect(lifecycle).resolves.toBe('confirmed')
  })

  it('keeps a timeout rejection coordinated while HTTP is still pending', async () => {
    vi.useFakeTimers()
    const manager = createResizeConfirmationManager()
    const pending = manager.begin('media-1', 'large')
    if (!pending) throw new Error('Expected resize to start')

    let resolveHttp: (() => void) | undefined
    const http = new Promise<void>(resolve => { resolveHttp = resolve })
    const lifecycle = awaitSocketConfirmedResize(manager, pending, http)

    await vi.advanceTimersByTimeAsync(5_000)
    expect(manager.hasPending('media-1')).toBe(true)

    resolveHttp?.()
    await expect(lifecycle).rejects.toThrow('O backend respondeu, mas o device não confirmou o novo tamanho.')
    expect(manager.hasPending('media-1')).toBe(false)
  })

  it('retains the duplicate guard until the matching request is finished', async () => {
    vi.useFakeTimers()
    const manager = createResizeConfirmationManager()
    const first = manager.begin('media-1', 'large')
    if (!first) throw new Error('Expected first resize to start')

    const firstCancellation = expect(first.confirmation).rejects.toThrow('cancelled')
    manager.cancel(first, new Error('cancelled'))
    await firstCancellation
    expect(manager.begin('media-1', 'small')).toBeNull()

    manager.finish(first)
    const second = manager.begin('media-1', 'small')
    if (!second) throw new Error('Expected second resize to start')

    manager.finish(first)
    expect(manager.hasPending('media-1')).toBe(true)

    manager.cancelAll(new Error('cleanup'))
    await expect(second.confirmation).rejects.toThrow('cleanup')
  })

  it('settles a socket confirmation when the controller unmounts', async () => {
    const manager = createResizeConfirmationManager()
    const pending = manager.begin('media-1', 'large')
    if (!pending) throw new Error('Expected resize to start')

    const lifecycle = awaitSocketConfirmedResize(manager, pending, Promise.resolve())
    await Promise.resolve()
    manager.cancelAll(new Error('Studio desmontado.'))

    await expect(lifecycle).rejects.toThrow('Studio desmontado.')
    expect(manager.hasPending('media-1')).toBe(false)
  })
})

describe('resolveSkinsTarget', () => {
  const media = { id: 'media-1', type: 'media_player' } as Widget
  const monitor = { id: 'monitor-1', type: 'system_monitor' } as Widget
  const widgets = [media, monitor]

  it('follows the inspector selection while there is no override', () => {
    expect(resolveSkinsTarget(undefined, monitor, widgets)).toBe(monitor)
    expect(resolveSkinsTarget(undefined, null, widgets)).toBeNull()
  })

  it('honours an explicit target and an explicit clear', () => {
    expect(resolveSkinsTarget('media-1', monitor, widgets)).toBe(media)
    expect(resolveSkinsTarget(null, monitor, widgets)).toBeNull()
  })

  it('falls back to no target when the override no longer exists', () => {
    expect(resolveSkinsTarget('gone', monitor, widgets)).toBeNull()
  })
})

describe('destructive confirmation', () => {
  // Regressão: "Limpar painel" exigia três cliques — o estúdio armava no 1º
  // clique e o hook armava no 2º, então só o 3º limpava (e o 2º anunciava
  // "Painel limpo." sem nada acontecer). O passo tem que ser: armar → executar.
  it('arms on the first click and runs only on the second', () => {
    expect(confirmationStep(false)).toEqual({ armed: true, run: false })
    expect(confirmationStep(true)).toEqual({ armed: false, run: true })
  })
})

describe('layoutRevision', () => {
  const clock = (gridColumn: number): Widget => ({
    id: 'clock-1',
    type: 'clock',
    label: 'Relógio',
    size: 'medium',
    use_24h: true,
    show_seconds: false,
    show_date: true,
    gridColumn,
    gridRow: 0,
  })

  it('changes when a widget moves even though the widget count stays the same', () => {
    // Um move mantém a contagem de widgets — por isso a assinatura, e não a
    // contagem, é o gatilho de recarga do histórico (senão o "Desfazer" fica preso).
    expect([clock(0)].length).toBe([clock(1)].length)
    expect(layoutRevision([clock(0)])).not.toBe(layoutRevision([clock(1)]))
    expect(layoutRevision([clock(0)])).toBe(layoutRevision([clock(0)]))
  })

  it('ignores tick state so the studio does not refetch and re-animate every second', () => {
    const stopwatch = (elapsed_cs: number): Widget => ({
      id: 'sw-1', type: 'stopwatch', size: 'large', running: true, elapsed_cs, laps: [], gridColumn: 0, gridRow: 0,
    })
    expect(layoutRevision([stopwatch(100)])).toBe(layoutRevision([stopwatch(200)]))
  })

  it('changes when a skin or the size changes', () => {
    const base = clock(0)
    expect(layoutRevision([base])).not.toBe(layoutRevision([{ ...base, size: 'large' }]))
    expect(layoutRevision([base])).not.toBe(layoutRevision([{ ...base, _skin_html: '<div/>' } as Widget]))
  })
})
