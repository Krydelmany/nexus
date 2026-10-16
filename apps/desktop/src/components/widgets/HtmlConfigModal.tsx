import { useState } from 'react'
import type { ConfigField, HtmlWidget } from 'shared-types'
import { Dialog, DialogBody, DialogFooter, DialogHeader } from '../shared/Dialog'
import { Notice } from '../shared/Notice'
import './html-config-modal.css'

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
    // Salvando segura Esc e clique fora: fechar no meio da gravação perderia o resultado.
    <Dialog width={460} labelledBy="html-config-modal-title" locked={saving} onClose={onClose}>
      <DialogHeader
        titleId="html-config-modal-title"
        eyebrow="Conteúdo do widget"
        title={widget.label ?? 'Configurar widget'}
        onClose={onClose}
        closeLabel="Fechar configuração"
        closeDisabled={saving}
      />

      <DialogBody>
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

        {saveError && <Notice kind="error" className="html-config-modal__feedback">{saveError}</Notice>}
      </DialogBody>

      <DialogFooter>
        <button type="button" className="nx-btn" onClick={onClose} disabled={saving}>
          Cancelar
        </button>
        <button type="button" className="nx-btn nx-btn--primary" onClick={handleSave} disabled={saving}>
          {saving ? 'Salvando…' : 'Salvar'}
        </button>
      </DialogFooter>
    </Dialog>
  )
}
