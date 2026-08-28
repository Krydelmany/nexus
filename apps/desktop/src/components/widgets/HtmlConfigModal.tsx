import { useEffect, useRef, useState } from 'react'
import type { ConfigField, HtmlWidget } from 'shared-types'

interface Props {
  widget: HtmlWidget
  onSave: (widgetId: string, config: Record<string, string | number | boolean>) => Promise<void>
  onClose: () => void
}

export function HtmlConfigModal({ widget, onSave, onClose }: Props) {
  const schema: ConfigField[] = widget._config_schema ?? []
  const [values, setValues] = useState<Record<string, string | number | boolean>>(widget._config ?? {})
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const dialogRef = useRef<HTMLDivElement>(null)
  const returnFocusRef = useRef<HTMLElement | null>(null)
  const savingRef = useRef(false)
  const onCloseRef = useRef(onClose)

  const requestClose = () => {
    if (!savingRef.current) onClose()
  }

  useEffect(() => {
    savingRef.current = saving
  }, [saving])

  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  useEffect(() => {
    returnFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const focusableSelector = 'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
    const frame = requestAnimationFrame(() => dialogRef.current?.querySelector<HTMLElement>(focusableSelector)?.focus())
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        if (!savingRef.current) onCloseRef.current()
        return
      }
      if (event.key !== 'Tab') return
      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(focusableSelector)
      if (!focusable?.length) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      cancelAnimationFrame(frame)
      document.removeEventListener('keydown', handleKeyDown)
      requestAnimationFrame(() => returnFocusRef.current?.focus())
    }
  }, [])

  const handleSave = async () => {
    if (saving) return
    setSaving(true)
    setSaveError(null)
    try {
      await onSave(widget.id, values)
      onClose()
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : 'Não foi possível salvar a configuração.')
    } finally {
      setSaving(false)
    }
  }

  const set = (key: string, value: string | number | boolean) =>
    setValues(current => ({ ...current, [key]: value }))

  return (
    <div
      className="html-config-modal__backdrop"
      onMouseDown={event => {
        if (event.currentTarget === event.target) requestClose()
      }}
    >
      <div
        ref={dialogRef}
        className="html-config-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="html-config-modal-title"
      >
        <header className="html-config-modal__header">
          <div>
            <span>Conteúdo do widget</span>
            <h2 id="html-config-modal-title">{widget.label ?? 'Configurar widget'}</h2>
          </div>
          <button type="button" aria-label="Fechar configuração" onClick={requestClose} disabled={saving}>
            ×
          </button>
        </header>

        <div className="html-config-modal__fields">
          {schema.map(field => {
            const id = `html-config-${widget.id}-${field.key}`
            return (
              <div key={field.key} className="html-config-modal__field">
                <label htmlFor={id}>{field.label}</label>
                {field.type === 'text' && (
                  <input
                    id={id}
                    type="text"
                    value={String(values[field.key] ?? '')}
                    disabled={saving}
                    onChange={event => set(field.key, event.target.value)}
                  />
                )}
                {field.type === 'number' && (
                  <input
                    id={id}
                    type="number"
                    value={Number(values[field.key] ?? 0)}
                    min={field.min}
                    max={field.max}
                    disabled={saving}
                    onChange={event => set(field.key, Number(event.target.value))}
                  />
                )}
                {field.type === 'range' && (
                  <div className="html-config-modal__range">
                    <input
                      id={id}
                      type="range"
                      value={Number(values[field.key] ?? 0)}
                      min={field.min ?? 0}
                      max={field.max ?? 100}
                      step={field.step ?? 1}
                      disabled={saving}
                      onChange={event => set(field.key, Number(event.target.value))}
                    />
                    <output htmlFor={id}>{Number(values[field.key] ?? 0)}</output>
                  </div>
                )}
                {field.type === 'toggle' && (
                  <label className="html-config-modal__toggle" htmlFor={id}>
                    <input
                      id={id}
                      type="checkbox"
                      checked={Boolean(values[field.key])}
                      disabled={saving}
                      onChange={event => set(field.key, event.target.checked)}
                    />
                    <span>{values[field.key] ? 'Ativado' : 'Desativado'}</span>
                  </label>
                )}
              </div>
            )
          })}
        </div>

        {saveError && <p className="html-config-modal__feedback" role="alert">{saveError}</p>}

        <footer className="html-config-modal__actions">
          <button type="button" className="studio-button studio-button--quiet" onClick={requestClose} disabled={saving}>
            Cancelar
          </button>
          <button type="button" className="studio-button" onClick={handleSave} disabled={saving}>
            {saving ? 'Salvando…' : 'Salvar'}
          </button>
        </footer>
      </div>
    </div>
  )
}
