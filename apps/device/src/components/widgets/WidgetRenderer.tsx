import type { Widget, ActionPayload } from 'shared-types'
import { ButtonWidget } from './ButtonWidget'
import { SliderWidget } from './SliderWidget'
import { TextWidget } from './TextWidget'
import { TimerWidget } from './TimerWidget'
import { StatWidget } from './StatWidget'
import { MediaPlayerWidget } from './MediaPlayerWidget'

export function WidgetRenderer({ widget, onAction }: { widget: Widget, onAction: (action: ActionPayload) => void }) {
  switch (widget.type) {
    case 'button':
      return <ButtonWidget widget={widget} onAction={onAction} />
    case 'slider':
      return <SliderWidget widget={widget} onAction={onAction} />
    case 'text':
      return <TextWidget widget={widget} />
    case 'timer':
      return <TimerWidget widget={widget as any} onAction={onAction} />
    case 'stat':
      return <StatWidget widget={widget as any} />
    case 'media_player':
      return <MediaPlayerWidget widget={widget as any} onAction={onAction} />
    default:
      return (
        <div className="rounded-xl p-3 border" style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.04)' }}>
          <span className="text-[11px]" style={{ color: 'var(--text-tertiary)' }}>
            Widget desconhecido: {(widget as any).type}
          </span>
        </div>
      )
  }
}
