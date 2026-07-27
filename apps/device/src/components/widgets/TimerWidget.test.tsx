import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { TimerWidget as TimerWidgetData } from 'shared-types'
import { TimerWidget } from './TimerWidget'
import { getTimerTapAction } from './timerWidgetLogic'

const makeTimer = (overrides: Partial<TimerWidgetData> = {}): TimerWidgetData => ({
  id: 'timer_1',
  type: 'timer',
  mode: 'countdown',
  duration: 60,
  remaining: 60,
  running: false,
  ...overrides,
})

describe('TimerWidget completion', () => {
  it('shows the completed status at zero', () => {
    const markup = renderToStaticMarkup(
      <TimerWidget widget={makeTimer({ remaining: 0 })} onAction={vi.fn()} />
    )

    expect(markup).toContain('Finalizado · toque para reiniciar')
  })

  it('restarts a completed timer and toggles an unfinished timer', () => {
    expect(getTimerTapAction(makeTimer({ remaining: 0 })).command).toBe('timer.restart')
    expect(getTimerTapAction(makeTimer({ remaining: 30 })).command).toBe('timer.toggle')
  })
})
