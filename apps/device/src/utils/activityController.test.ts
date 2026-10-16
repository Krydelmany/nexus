import { describe, expect, it } from 'vitest'
import type { DeviceActivityPayload } from 'shared-types'
import {
  IDLE_ACTIVITY,
  createActivityController,
  isDeviceActivityPayload,
  type ActivityView,
} from './activityController'

/** Relógio manual: o teste decide quando cada temporizador dispara. */
function harness() {
  let now = 0
  let nextHandle = 1
  const timers = new Map<number, { at: number; run: () => void }>()
  const views: ActivityView[] = []
  const controller = createActivityController({
    onChange: view => views.push(view),
    setTimer: (run, ms) => {
      const handle = nextHandle++
      timers.set(handle, { at: now + ms, run })
      return handle
    },
    clearTimer: handle => { timers.delete(handle as number) },
  })
  const advance = (ms: number) => {
    const target = now + ms
    for (;;) {
      const due = [...timers.entries()].filter(([, timer]) => timer.at <= target).sort((a, b) => a[1].at - b[1].at)[0]
      if (!due) break
      now = due[1].at
      timers.delete(due[0])
      due[1].run()
    }
    now = target
  }
  const phases = () => views.map(view => view.phase)
  return { controller, advance, views, phases, pending: () => timers.size }
}

const start = (id: string, kind: DeviceActivityPayload['kind'] = 'chat', target: string | null = null): DeviceActivityPayload =>
  ({ id, phase: 'start', kind, target_widget_id: target })
const end = (id: string, kind: DeviceActivityPayload['kind'] = 'chat', phase: 'end' | 'error' = 'end'): DeviceActivityPayload =>
  ({ id, phase, kind, target_widget_id: null })

describe('activity controller', () => {
  it('stays dark for fast operations so the screen never flashes', () => {
    const { controller, advance, views } = harness()

    controller.apply(start('a'))
    advance(200)
    controller.apply(end('a'))
    advance(5_000)

    expect(views).toEqual([])
  })

  it('lights up after the delay, then says done and fades back to idle', () => {
    const { controller, advance, phases } = harness()

    controller.apply(start('a', 'skin', 'media-1'))
    advance(250)
    expect(phases()).toEqual(['working'])

    controller.apply(end('a', 'skin'))
    expect(phases()).toEqual(['working', 'done'])

    advance(900)
    expect(phases()).toEqual(['working', 'done', 'idle'])
  })

  it('carries the kind and the target widget while working', () => {
    const { controller, advance, views } = harness()

    controller.apply(start('a', 'skin', 'media-1'))
    advance(250)

    expect(views[0]).toEqual({ phase: 'working', kind: 'skin', targetWidgetId: 'media-1' })
  })

  it('reports an error outcome when the operation fails', () => {
    const { controller, advance, phases } = harness()

    controller.apply(start('a'))
    advance(300)
    controller.apply(end('a', 'chat', 'error'))

    expect(phases()).toEqual(['working', 'error'])
  })

  it('merges simultaneous activities and lets the skin win over the chat', () => {
    const { controller, advance, views } = harness()

    controller.apply(start('chat-1', 'chat'))
    advance(250)
    controller.apply(start('skin-1', 'skin', 'media-1'))

    expect(views.at(-1)).toEqual({ phase: 'working', kind: 'skin', targetWidgetId: 'media-1' })

    controller.apply(end('skin-1', 'skin'))
    expect(views.at(-1)).toEqual({ phase: 'working', kind: 'chat', targetWidgetId: null })
  })

  it('resumes at once when a new activity starts while the light is still fading', () => {
    const { controller, advance, phases } = harness()

    controller.apply(start('a'))
    advance(250)
    controller.apply(end('a'))
    advance(300)
    controller.apply(start('b'))

    expect(phases()).toEqual(['working', 'done', 'working'])
    advance(5_000)
    expect(phases()).toEqual(['working', 'done', 'working'])
  })

  it('gives up on an activity whose end never arrives', () => {
    const { controller, advance, phases } = harness()

    controller.apply(start('lost'))
    advance(250)
    advance(20_000)

    expect(phases()).toEqual(['working', 'done'])
    advance(900)
    expect(phases().at(-1)).toBe('idle')
  })

  it('ignores an end for an activity it never saw and duplicate ends', () => {
    const { controller, advance, views } = harness()

    controller.apply(end('ghost'))
    controller.apply(start('a'))
    advance(250)
    controller.apply(end('a'))
    controller.apply(end('a'))

    expect(views.map(view => view.phase)).toEqual(['working', 'done'])
  })

  it('reset drops everything and clears every timer (socket lost)', () => {
    const { controller, advance, phases, pending } = harness()

    controller.apply(start('a'))
    advance(250)
    controller.reset()

    expect(phases()).toEqual(['working', 'idle'])
    expect(pending()).toBe(0)
  })

  it('starts idle', () => {
    expect(IDLE_ACTIVITY).toEqual({ phase: 'idle', kind: null, targetWidgetId: null })
  })
})

describe('isDeviceActivityPayload', () => {
  it('accepts valid payloads and rejects anything else', () => {
    expect(isDeviceActivityPayload({ id: 'x', phase: 'start', kind: 'chat', target_widget_id: null })).toBe(true)
    expect(isDeviceActivityPayload({ id: 'x', phase: 'end', kind: 'skin', target_widget_id: 'm1' })).toBe(true)
    expect(isDeviceActivityPayload({ id: 'x', phase: 'boom', kind: 'chat' })).toBe(false)
    expect(isDeviceActivityPayload({ id: 'x', phase: 'start', kind: 'unknown' })).toBe(false)
    expect(isDeviceActivityPayload(null)).toBe(false)
    expect(isDeviceActivityPayload('start')).toBe(false)
  })
})
