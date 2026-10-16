import { useEffect, useState } from 'react'
import type { Widget } from 'shared-types'
import { WIDGET_TYPE_LABELS } from '../widget-studio/widgetCatalog'
import { requestSaveSkin, requestSkinStatus } from '../widget-studio/widgetStudioApi'
import { isSkinnableWidget } from '../widget-studio/widgetStudioState'
import './skin-save.css'

type RowState =
  | { phase: 'checking' }
  | { phase: 'unsaved' }
  | { phase: 'naming' }
  | { phase: 'saving' }
  | { phase: 'saved'; name: string }
  | { phase: 'library'; name: string }

function skinHtml(widget: Widget): string {
  return (widget as { _skin_html?: string })._skin_html ?? ''
}

function SkinSaveRow({ widget }: { widget: Widget }) {
  const label = widget.label ?? WIDGET_TYPE_LABELS[widget.type]
  const [state, setState] = useState<RowState>({ phase: 'checking' })
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)

  // A linha é recriada (key) quando a skin do widget muda, então só consulta uma vez.
  useEffect(() => {
    let cancelled = false
    requestSkinStatus(widget.id)
      .then(status => {
        if (cancelled) return
        setState(status.saved && status.skin ? { phase: 'library', name: status.skin.name } : { phase: 'unsaved' })
      })
      .catch(() => { if (!cancelled) setState({ phase: 'unsaved' }) })
    return () => { cancelled = true }
  }, [widget.id])

  // Skin que já está na biblioteca não precisa de nada aqui.
  if (state.phase === 'checking' || state.phase === 'library') return null

  const save = async () => {
    const trimmed = name.trim()
    if (!trimmed || state.phase === 'saving') return
    setError(null)
    setState({ phase: 'saving' })
    try {
      const response = await requestSaveSkin(widget.id, trimmed)
      setState({ phase: 'saved', name: response.skin.name })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Não foi possível salvar a skin.')
      setState({ phase: 'naming' })
    }
  }

  if (state.phase === 'saved') {
    return (
      <div className="skin-save__row" data-saved="true">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
        <p>Skin de {label} salva como <strong>{state.name}</strong>.</p>
      </div>
    )
  }

  const naming = state.phase === 'naming' || state.phase === 'saving'

  return (
    <div className="skin-save__row">
      <div className="skin-save__head">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 3c.7 5.2 3.9 8.4 9 9-5.1.6-8.3 3.8-9 9-.7-5.2-3.9-8.4-9-9 5.1-.6 8.3-3.8 9-9Z" />
        </svg>
        <p>{label} tem uma skin personalizada que ainda não está salva.</p>
      </div>

      {!naming ? (
        <button
          type="button"
          className="nx-btn nx-btn--soft skin-save__action"
          onClick={() => { setName(`Skin ${label}`); setState({ phase: 'naming' }) }}
        >
          Salvar skin
        </button>
      ) : (
        <form
          className="skin-save__form"
          onSubmit={event => { event.preventDefault(); void save() }}
        >
          <label className="skin-save__label" htmlFor={`skin-save-${widget.id}`}>Nome da skin</label>
          <div className="skin-save__fields">
            <input
              id={`skin-save-${widget.id}`}
              className="skin-save__input"
              value={name}
              autoFocus
              maxLength={60}
              disabled={state.phase === 'saving'}
              onChange={event => setName(event.target.value)}
            />
            <button
              type="submit"
              className="nx-btn nx-btn--primary skin-save__action"
              disabled={!name.trim() || state.phase === 'saving'}
            >
              {state.phase === 'saving' ? 'Salvando…' : 'Salvar'}
            </button>
          </div>
          {error && <p className="skin-save__error" role="alert">{error}</p>}
        </form>
      )}
    </div>
  )
}

/**
 * Salvar a skin que o assistente aplicou, sem sair do chat. Só aparece quando um
 * widget tem uma skin personalizada que ainda não está na biblioteca; o mesmo
 * atalho existe no inspetor da tela de Widgets.
 */
export function SkinSaveSection({ widgets }: { widgets: Widget[] }) {
  const skinned = widgets.filter(widget => isSkinnableWidget(widget) && skinHtml(widget))
  return (
    <div className="skin-save">
      {skinned.map(widget => (
        <SkinSaveRow key={`${widget.id}:${skinHtml(widget).length}`} widget={widget} />
      ))}
    </div>
  )
}
