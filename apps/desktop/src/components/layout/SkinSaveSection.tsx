import { useEffect, useState, type KeyboardEvent } from 'react'
import type { Widget } from 'shared-types'
import { WIDGET_TYPE_LABELS } from '../widget-studio/widgetCatalog'
import { requestSaveSkin, requestSkinStatus } from '../widget-studio/widgetStudioApi'
import { isSkinnableWidget } from '../widget-studio/widgetStudioState'
import './skin-save.css'

export const SKIN_NAME_MAX = 60

type RowState =
  | { phase: 'checking' }
  | { phase: 'unsaved' }
  | { phase: 'naming' }
  | { phase: 'saving' }
  | { phase: 'saved'; name: string }
  | { phase: 'library'; name: string }

export type SkinSavePhase = 'unsaved' | 'naming' | 'saving'

function skinHtml(widget: Widget): string {
  return (widget as { _skin_html?: string })._skin_html ?? ''
}

function WidgetName({ label }: { label: string }) {
  return <span className="skin-save__widget">{label}</span>
}

type SkinSaveRowViewProps = {
  widgetId: string
  label: string
  phase: SkinSavePhase
  name: string
  error: string | null
  onStart: () => void
  onCancel: () => void
  onNameChange: (name: string) => void
  onSubmit: () => void
}

/**
 * O cartão em si, sem estado: o aviso com o nome do widget em destaque e, ao
 * pedir para salvar, o aviso encolhe e dá lugar à caixa do nome.
 */
export function SkinSaveRowView({
  widgetId, label, phase, name, error, onStart, onCancel, onNameChange, onSubmit,
}: SkinSaveRowViewProps) {
  const naming = phase !== 'unsaved'
  const saving = phase === 'saving'
  const inputId = `skin-save-${widgetId}`

  const onKeyDown = (event: KeyboardEvent<HTMLFormElement>) => {
    if (event.key === 'Escape' && !saving) {
      event.preventDefault()
      onCancel()
    }
  }

  return (
    <div className="skin-save__row" data-phase={naming ? 'naming' : 'idle'}>
      {/* O aviso fica no DOM para encolher com animação; fora de foco enquanto some. */}
      <div className="skin-save__collapse" aria-hidden={naming} inert={naming}>
        <div className="skin-save__collapse-inner">
          <div className="skin-save__head">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 3c.7 5.2 3.9 8.4 9 9-5.1.6-8.3 3.8-9 9-.7-5.2-3.9-8.4-9-9 5.1-.6 8.3-3.8 9-9Z" />
            </svg>
            <p><WidgetName label={label} /> tem uma skin personalizada que ainda não está salva.</p>
          </div>
          <button type="button" className="nx-btn nx-btn--soft skin-save__action" onClick={onStart}>
            Salvar skin
          </button>
        </div>
      </div>

      {naming && (
        <form
          className="skin-save__form"
          onSubmit={event => { event.preventDefault(); onSubmit() }}
          onKeyDown={onKeyDown}
        >
          <label className="skin-save__title" htmlFor={inputId}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 3a9 9 0 1 0 0 18c1.2 0 2-.8 2-1.8 0-.5-.2-.9-.5-1.2-.3-.3-.5-.7-.5-1.2 0-1 .8-1.8 1.8-1.8H17a4 4 0 0 0 4-4C21 6.5 17 3 12 3Z" />
              <circle cx="7.5" cy="11" r="1.1" />
              <circle cx="10.5" cy="7.5" r="1.1" />
              <circle cx="15" cy="7.8" r="1.1" />
            </svg>
            <span>Nome da skin de <WidgetName label={label} /></span>
          </label>
          <div className="skin-save__field">
            <input
              id={inputId}
              className="skin-save__input"
              value={name}
              autoFocus
              maxLength={SKIN_NAME_MAX}
              placeholder="Ex.: Terminal verde"
              disabled={saving}
              onFocus={event => event.currentTarget.select()}
              onChange={event => onNameChange(event.target.value)}
              aria-describedby={`${inputId}-count`}
            />
            <span id={`${inputId}-count`} className="skin-save__count" aria-live="polite">
              {name.length}/{SKIN_NAME_MAX}
            </span>
          </div>
          <div className="skin-save__buttons">
            <button type="button" className="nx-btn skin-save__action" onClick={onCancel} disabled={saving}>
              Cancelar
            </button>
            <button type="submit" className="nx-btn nx-btn--primary skin-save__action" disabled={!name.trim() || saving}>
              {saving ? 'Salvando…' : 'Salvar'}
            </button>
          </div>
          {error && <p className="skin-save__error" role="alert">{error}</p>}
        </form>
      )}
    </div>
  )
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
        <p>Skin de <WidgetName label={label} /> salva como <strong>{state.name}</strong>.</p>
      </div>
    )
  }

  return (
    <SkinSaveRowView
      widgetId={widget.id}
      label={label}
      phase={state.phase}
      name={name}
      error={error}
      onStart={() => { setName(`Skin ${label}`); setError(null); setState({ phase: 'naming' }) }}
      onCancel={() => { setError(null); setState({ phase: 'unsaved' }) }}
      onNameChange={setName}
      onSubmit={() => { void save() }}
    />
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
