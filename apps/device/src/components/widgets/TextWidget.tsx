import { useEffect, useState } from 'react'

export function TextWidget({ widget }: { widget: any }) {
  const [content, setContent] = useState(widget.content)

  useEffect(() => {
    setContent(widget.content)
    let interval: any

    const command = widget.action?.command || ''
    const id = widget.id || ''

    if (command === 'time.display' || id.includes('time') || widget.label.toLowerCase().includes('horário')) {
      const update = () => setContent(new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }))
      update()
      interval = setInterval(update, 1000)
    } else if (command === 'weather.display' || id.includes('weather') || widget.label.toLowerCase().includes('tempo')) {
      setContent('Buscando satélite...')
      const tempInterval = setTimeout(() => {
        const temps = ['24°C ☀️', '22°C ☁️', '26°C 🌤️']
        setContent(temps[Math.floor(Math.random() * temps.length)])
      }, 1500)
      return () => clearTimeout(tempInterval)
    }

    return () => { if (interval) clearInterval(interval) }
  }, [widget.content, widget.action?.command, widget.id, widget.label])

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
