import { useState } from 'react'
import type { ConfigField, HtmlWidget } from 'shared-types'

interface Props {
  widget: HtmlWidget
  onSave: (widgetId: string, config: Record<string, string | number | boolean>) => void
  onClose: () => void
}

export function HtmlConfigModal({ widget, onSave, onClose }: Props) {
  const schema: ConfigField[] = widget._config_schema ?? []
  const [values, setValues] = useState<Record<string, string | number | boolean>>(widget._config ?? {})

  const handleSave = () => {
    onSave(widget.id, values)
    onClose()
  }

  const set = (key: string, value: string | number | boolean) =>
    setValues(v => ({ ...v, [key]: value }))

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center"
      style={{ background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)' }}
      onClick={onClose}
    >
      <div
        className="rounded-2xl border p-5 flex flex-col gap-4 w-80"
        style={{ background: 'var(--surface-1)', borderColor: 'rgba(255,255,255,0.08)' }}
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>
            {widget.label ?? 'Configurar Widget'}
          </h3>
          <button
            onClick={onClose}
            className="p-1 rounded-md hover:bg-white/5 transition-colors"
            style={{ color: 'var(--text-tertiary)' }}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div className="flex flex-col gap-3">
          {schema.map(field => (
            <div key={field.key} className="flex flex-col gap-1">
              <label className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                {field.label}
              </label>
              {field.type === 'text' && (
                <input
                  type="text"
                  value={String(values[field.key] ?? '')}
                  onChange={e => set(field.key, e.target.value)}
                  className="rounded-lg px-3 py-1.5 text-sm outline-none border focus:border-[var(--accent)]"
                  style={{ background: 'var(--surface-2)', borderColor: 'rgba(255,255,255,0.08)', color: 'var(--text-primary)' }}
                />
              )}
              {field.type === 'number' && (
                <input
                  type="number"
                  value={Number(values[field.key] ?? 0)}
                  min={field.min}
                  max={field.max}
                  onChange={e => set(field.key, Number(e.target.value))}
                  className="rounded-lg px-3 py-1.5 text-sm outline-none border focus:border-[var(--accent)]"
                  style={{ background: 'var(--surface-2)', borderColor: 'rgba(255,255,255,0.08)', color: 'var(--text-primary)', fontFamily: 'var(--font-sans)' }}
                />
              )}
              {field.type === 'range' && (
                <div className="flex items-center gap-2">
                  <input
                    type="range"
                    value={Number(values[field.key] ?? 0)}
                    min={field.min ?? 0}
                    max={field.max ?? 100}
                    step={field.step ?? 1}
                    onChange={e => set(field.key, Number(e.target.value))}
                    className="flex-1"
                    style={{ accentColor: 'var(--accent)' }}
                  />
                  <span className="text-xs w-8 text-right" style={{ fontFamily: 'var(--font-sans)', color: 'var(--text-secondary)' }}>
                    {Number(values[field.key] ?? 0)}
                  </span>
                </div>
              )}
              {field.type === 'toggle' && (
                <label className="flex items-center gap-2 cursor-pointer w-fit">
                  <input
                    type="checkbox"
                    checked={!!values[field.key]}
                    onChange={e => set(field.key, e.target.checked)}
                    className="w-4 h-4 rounded"
                    style={{ accentColor: 'var(--accent)' }}
                  />
                  <span className="text-xs" style={{ color: 'var(--text-tertiary)' }}>
                    {values[field.key] ? 'Ativado' : 'Desativado'}
                  </span>
                </label>
              )}
            </div>
          ))}
        </div>

        <div className="flex gap-2 pt-1">
          <button
            onClick={onClose}
            className="flex-1 py-1.5 rounded-lg text-sm font-medium border transition-colors hover:bg-white/5"
            style={{ borderColor: 'rgba(255,255,255,0.08)', color: 'var(--text-tertiary)' }}
          >
            Cancelar
          </button>
          <button
            onClick={handleSave}
            className="flex-1 py-1.5 rounded-lg text-sm font-medium transition-colors hover:brightness-110"
            style={{ background: 'var(--accent)', color: '#fff' }}
          >
            Salvar
          </button>
        </div>
      </div>
    </div>
  )
}
