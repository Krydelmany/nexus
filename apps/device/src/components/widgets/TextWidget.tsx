import { useEffect, useRef, useMemo, useState } from 'react'
import type { TextWidget as TextWidgetData } from 'shared-types'

type TextWidgetExtended = TextWidgetData & { action?: { command?: string } }

export function TextWidget({ widget }: { widget: TextWidgetExtended }) {
  const command = widget.action?.command || ''
  const widgetId = widget.id || ''
  const widgetLabel = widget.label ?? ''

  const isTimeWidget = useMemo(() =>
    command === 'time.display' || widgetId.includes('time') || widgetLabel.toLowerCase().includes('horário'),
    [command, widgetId, widgetLabel]
  )

  const isWeatherWidget = useMemo(() =>
    command === 'weather.display' || widgetId.includes('weather') || widgetLabel.toLowerCase().includes('tempo'),
    [command, widgetId, widgetLabel]
  )

  // Para widgets dinâmicos (time/weather), usamos estado local
  // Para widgets normais, usamos a prop diretamente
  const [dynamicContent, setDynamicContent] = useState<string | null>(() => {
    if (isTimeWidget) return new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
    if (isWeatherWidget) return 'Buscando satélite...'
    return null
  })

  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    if (isTimeWidget) {
      const update = () => setDynamicContent(new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }))
      intervalRef.current = setInterval(update, 1000)
      return () => { if (intervalRef.current) clearInterval(intervalRef.current) }
    }

    if (isWeatherWidget) {
      const timer = setTimeout(() => {
        const temps = ['24°C ☀️', '22°C ☁️', '26°C 🌤️']
        setDynamicContent(temps[Math.floor(Math.random() * temps.length)])
      }, 1500)
      return () => clearTimeout(timer)
    }
  }, [isTimeWidget, isWeatherWidget])

  // Content final: usa dynamicContent para widgets dinâmicos, senão usa a prop
  const content = dynamicContent ?? widget.content

  return (
    <div className="widget-card rounded-xl p-3.5 border flex flex-col col-span-2"
      style={{ background: 'linear-gradient(180deg, var(--surface-1) 0%, rgba(59, 130, 246, 0.03) 100%)', borderColor: 'rgba(255,255,255,0.04)' }}>
      <div className="flex items-center gap-1.5 mb-2">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--cpu-blue)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="4" y="4" width="16" height="16" rx="2" /><rect x="9" y="9" width="6" height="6" />
          <line x1="9" y1="2" x2="9" y2="4" /><line x1="15" y1="2" x2="15" y2="4" />
          <line x1="9" y1="20" x2="9" y2="22" /><line x1="15" y1="20" x2="15" y2="22" />
        </svg>
        <span className="text-[11px] font-medium" style={{ color: 'var(--text-tertiary)' }}>{widget.label}</span>
      </div>
      <pre className="text-[11px] leading-relaxed whitespace-pre-wrap" style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)' }}>
        {content}
      </pre>
    </div>
  )
}
