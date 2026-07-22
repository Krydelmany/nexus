import type { ActionPayload, TimerWidget as TimerWidgetData } from 'shared-types'

export function getTimerTapAction(widget: TimerWidgetData): ActionPayload {
  const command = (widget.remaining ?? 0) <= 0 && !widget.running
    ? 'timer.restart'
    : 'timer.toggle'
  return { command, args: { widget_state: widget } }
}
