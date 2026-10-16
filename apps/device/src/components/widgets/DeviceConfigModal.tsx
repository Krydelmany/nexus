import { useState } from 'react'
import type { ConfigField, HtmlWidget } from 'shared-types'
import { TouchSlider } from './TouchSlider'

interface Props {
  widget: HtmlWidget
  onSave: (widgetId: string, config: Record<string, string | number | boolean>) => void
  onClose: () => void
}

export function DeviceConfigModal({ widget, onSave, onClose }: Props) {
  const schema: ConfigField[] = widget._config_schema ?? []
  const [values, setValues] = useState<Record<string, string | number | boolean>>(
    widget._config ?? {}
  )

  const set = (key: string, val: string | number | boolean) =>
    setValues(v => ({ ...v, [key]: val }))

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 100,
      background: 'rgba(0,0,0,0.92)',
      display: 'flex', flexDirection: 'column',
    }}>

      {/* Header */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '12px 16px', borderBottom: '1px solid var(--border)',
        background: 'var(--surface-1)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="3"/>
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
          </svg>
          <span style={{ color: 'var(--text-primary)', fontWeight: 600, fontSize: 15 }}>
            {widget.label ?? 'Configurar'}
          </span>
        </div>
        <button
          onPointerUp={onClose}
          style={{
            width: 44, height: 44, display: 'flex', alignItems: 'center', justifyContent: 'center',
            color: 'var(--text-tertiary)', background: 'transparent', border: 'none', cursor: 'pointer',
            fontSize: 20, borderRadius: 8,
          }}
        >
          ✕
        </button>
      </div>

      {/* Campos */}
      <div style={{
        flex: 1, overflowY: 'auto', padding: '16px',
        display: 'flex', flexDirection: 'column', gap: 20,
      }}>
        {schema.map(field => (
          <div key={field.key} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <label
              htmlFor={field.type === 'text' || field.type === 'number' ? `config-field-${field.key}` : undefined}
              style={{ color: 'var(--text-secondary)', fontSize: 12, fontWeight: 500 }}
            >
              {field.label}
            </label>

            {field.type === 'text' && (
              <input
                id={`config-field-${field.key}`}
                name={field.key}
                type="text"
                autoComplete="off"
                value={String(values[field.key] ?? '')}
                onChange={e => set(field.key, e.target.value)}
                style={{
                  background: 'var(--surface-2)', border: '1px solid var(--border)',
                  borderRadius: 10, padding: '0 14px', color: 'var(--text-primary)',
                  fontSize: 15, height: 48, width: '100%',
                  boxSizing: 'border-box',
                }}
              />
            )}

            {field.type === 'number' && (
              <input
                id={`config-field-${field.key}`}
                name={field.key}
                type="number"
                inputMode="numeric"
                value={Number(values[field.key] ?? 0)}
                min={field.min}
                max={field.max}
                onChange={e => set(field.key, Number(e.target.value))}
                style={{
                  background: 'var(--surface-2)', border: '1px solid var(--border)',
                  borderRadius: 10, padding: '0 14px', color: 'var(--text-primary)',
                  fontFamily: 'var(--font-mono)', fontSize: 15,
                  height: 48, width: '100%', boxSizing: 'border-box',
                }}
              />
            )}

            {field.type === 'range' && (() => {
              const min = field.min ?? 0
              const max = field.max ?? 100
              const step = field.step ?? 1
              const v = Number(values[field.key] ?? min)
              const pct = max > min ? ((v - min) / (max - min)) * 100 : 0
              return (
                <div style={{ display: 'flex', alignItems: 'center', gap: 12, height: 48 }}>
                  <TouchSlider
                    value={pct}
                    fillColor="var(--accent)"
                    trackColor="var(--surface-3)"
                    height="6px"
                    knob={true}
                    onChange={() => {}}
                    onChangeEnd={p => {
                      const raw = min + (p / 100) * (max - min)
                      set(field.key, Math.round(raw / step) * step)
                    }}
                  />
                  <span style={{
                    fontFamily: 'var(--font-mono)', color: 'var(--text-primary)',
                    fontSize: 14, minWidth: 40, textAlign: 'right',
                  }}>
                    {v}
                  </span>
                </div>
              )
            })()}

            {field.type === 'toggle' && (
              <button
                onPointerUp={() => set(field.key, !values[field.key])}
                style={{
                  height: 48, borderRadius: 10,
                  border: `1px solid ${values[field.key] ? 'var(--accent)' : 'var(--border)'}`,
                  background: values[field.key] ? 'color-mix(in srgb, var(--accent) 20%, transparent)' : 'var(--surface-2)',
                  color: values[field.key] ? 'var(--accent)' : 'var(--text-tertiary)',
                  fontSize: 14, fontWeight: 500, cursor: 'pointer', width: '100%',
                }}
              >
                {values[field.key] ? '✓ Ativado' : 'Desativado'}
              </button>
            )}
          </div>
        ))}
      </div>

      {/* Ações */}
      <div style={{
        display: 'flex', gap: 12, padding: '12px 16px',
        borderTop: '1px solid var(--border)', background: 'var(--surface-1)',
      }}>
        <button
          onPointerUp={onClose}
          style={{
            flex: 1, height: 48, borderRadius: 12, border: '1px solid var(--border)',
            background: 'transparent', color: 'var(--text-tertiary)', fontSize: 14, cursor: 'pointer',
          }}
        >
          Cancelar
        </button>
        <button
          onPointerUp={() => onSave(widget.id, values)}
          style={{
            flex: 1, height: 48, borderRadius: 12, border: 'none',
            background: 'var(--accent)', color: '#fff', fontSize: 14, fontWeight: 600, cursor: 'pointer',
          }}
        >
          Salvar
        </button>
      </div>
    </div>
  )
}
