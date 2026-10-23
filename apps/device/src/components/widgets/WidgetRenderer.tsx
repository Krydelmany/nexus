import type { Widget, ActionPayload, HtmlWidget as HtmlWidgetType, HtmlWidgetState } from 'shared-types'
import {
  DEFAULT_WIDGET_SIZE,
  WIDGET_SIZE_DIMENSIONS,
  getEffectiveWidgetCols,
  getWidgetLayoutMetrics,
} from 'shared-types'
import { DEVICE_THEME_TOKENS } from 'shared-types'
import { keepsDarkSurface } from '../../utils/deviceDisplay'
import { ButtonWidget } from './ButtonWidget'
import { ButtonGridWidget } from './ButtonGridWidget'
import { ReminderWidget } from './ReminderWidget'
import { SliderWidget } from './SliderWidget'
import { TextWidget } from './TextWidget'
import { TimerWidget } from './TimerWidget'
import { StatWidget } from './StatWidget'
import { MediaPlayerWidget } from './MediaPlayerWidget'
import { HtmlWidget } from './HtmlWidget'
import { SystemMonitorWidget } from './SystemMonitorWidget'
import { PomodoroWidget } from './PomodoroWidget'
import { WeatherWidget } from './WeatherWidget'
import { ClockWidget } from './ClockWidget'
import { StopwatchWidget } from './StopwatchWidget'
import { BatteryWidget } from './BatteryWidget'
import { ActionPanelWidget } from './ActionPanelWidget'

function getWidgetGridStyle(widget: Widget, layoutColumns: number): React.CSSProperties {
  const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small'
  const { rows } = WIDGET_SIZE_DIMENSIONS[size]
  const clampedCols = getEffectiveWidgetCols(widget, layoutColumns)
  const style: React.CSSProperties = {}

  if (widget.gridColumn !== undefined && widget.gridRow !== undefined) {
    style.gridColumn = `${widget.gridColumn + 1} / span ${clampedCols}`
    style.gridRow = `${widget.gridRow + 1} / span ${rows}`
  } else {
    if (clampedCols > 1) style.gridColumn = `span ${clampedCols}`
    if (rows > 1) style.gridRow = `span ${rows}`
  }

  return style
}

export function WidgetRenderer({
  widget,
  onAction,
  layoutColumns = 2,
  onConfigEdit,
  onHtmlStateSave,
  enterIndex,
  exitIndex,
  theme,
  activityRing,
  mode = 'dark',
}: {
  widget: Widget
  onAction: (action: ActionPayload) => void
  layoutColumns?: number
  onConfigEdit?: (widget: HtmlWidgetType) => void
  onHtmlStateSave?: (widgetId: string, state: HtmlWidgetState) => void
  enterIndex?: number
  // Animação de saída ("limpar tudo") — mutuamente exclusivo com enterIndex
  exitIndex?: number
  theme?: Record<string, string>
  // Este widget é o alvo de uma operação em andamento (skin sendo aplicada): anel de luz.
  activityRing?: 'working' | 'done' | 'error'
  mode?: 'light' | 'dark'
}) {
  const gridStyle = getWidgetGridStyle(widget, layoutColumns)
  const metrics = getWidgetLayoutMetrics(widget, layoutColumns, theme)

  const renderWidget = () => {
    switch (widget.type) {
      case 'button':
        return <ButtonWidget widget={widget} onAction={onAction} />
      case 'button_grid':
        return (
          <ButtonGridWidget
            widget={widget}
            onAction={onAction}
            effectiveCols={metrics.effectiveCols}
            layoutColumns={layoutColumns}
            theme={theme}
          />
        )
      case 'reminder':
        return <ReminderWidget widget={widget} onAction={onAction} />
      case 'slider':
        return <SliderWidget widget={widget} onAction={onAction} />
      case 'text':
        return <TextWidget widget={widget} />
      case 'timer':
        return <TimerWidget widget={widget} onAction={onAction} />
      case 'stat':
        return <StatWidget widget={widget} />
      case 'weather':
        return <WeatherWidget widget={widget} compactForScale={metrics.compactForScale} mode={mode} />
      case 'clock':
        return <ClockWidget widget={widget} />
      case 'stopwatch':
        return <StopwatchWidget widget={widget} onAction={onAction} />
      case 'battery':
        return <BatteryWidget widget={widget} />
      case 'action_panel':
        return <ActionPanelWidget widget={widget} />
      case 'system_monitor':
        return (
          <SystemMonitorWidget
            widget={widget}
            effectiveCols={metrics.effectiveCols}
            layoutColumns={layoutColumns}
            theme={theme}
          />
        )
      case 'pomodoro':
        return (
          <PomodoroWidget
            widget={widget}
            onAction={onAction}
            compactForScale={metrics.compactForScale}
          />
        )
      case 'media_player':
        return (
          <MediaPlayerWidget
            widget={widget}
            onAction={onAction}
            effectiveCols={metrics.effectiveCols}
            layoutColumns={layoutColumns}
            compactForScale={metrics.compactForScale}
            theme={theme}
          />
        )
      case 'html':
        return (
          <HtmlWidget
            widget={widget}
            effectiveCols={metrics.effectiveCols}
            layoutColumns={layoutColumns}
            onConfigEdit={onConfigEdit}
            onStateSave={onHtmlStateSave}
            theme={theme}
            mode={mode}
          />
        )
      default:
        return (
          <div
            className="h-full rounded-[26px] p-4 border flex items-center justify-center"
            style={{
              background: 'var(--surface-1)',
              borderColor: 'rgba(255,255,255,0.05)',
            }}
          >
            <span
              className="text-[11px]"
              style={{ color: 'var(--text-tertiary)', fontFamily: 'var(--font-mono)' }}
            >
              {(widget as { type: string }).type}
            </span>
          </div>
        )
    }
  }

  const animClass = exitIndex !== undefined ? 'widget-exit' : enterIndex !== undefined ? 'widget-enter' : undefined
  const animDelay = exitIndex !== undefined ? `${exitIndex * 40}ms`
    : enterIndex !== undefined ? `${enterIndex * 35}ms` : undefined

  return (
    <div
      className={animClass}
      style={{
        // No modo claro, quem pinta a própria imagem (ou HTML com cor fixa) continua escuro.
        ...(mode === 'light' && keepsDarkSurface(widget) ? DEVICE_THEME_TOKENS : {}),
        ...gridStyle,
        ...(widget._style ?? {}),
        // A escala solicitada pelo perfil continua disponível para a informação
        // principal; a escala local protege a altura física fixa do card.
        '--profile-ui-scale': String(metrics.requestedScale),
        '--primary-ui-scale': String(metrics.primaryScale),
        '--ui-scale': String(metrics.contentScale),
        height: '100%',
        position: 'relative',
        animationDelay: animDelay,
      } as React.CSSProperties}
      data-widget-size={metrics.size}
      data-profile-scaled={metrics.isScaled ? 'true' : 'false'}
    >
      {renderWidget()}
      {activityRing && <span className="widget-ring" data-phase={activityRing} aria-hidden="true" />}
    </div>
  )
}
