import { useEffect, useState } from 'react'
import { SERVER_URL } from '../../config'
import { useTheme } from '../../contexts/ThemeContext'
import { closeMenuOnFocusLeave } from './focusBoundary'

type Model = { id: string; label: string }

export function ChatModelPicker() {
  const { T, themeKey } = useTheme()
  const [current, setCurrent] = useState<Model | null>(null)
  const [models, setModels] = useState<Model[]>([])
  const [open, setOpen] = useState(false)
  const [switching, setSwitching] = useState(false)

  useEffect(() => {
    fetch(`${SERVER_URL}/api/model`)
      .then(response => response.json())
      .then(data => {
        setCurrent({ id: data.current_model, label: data.current_label })
        setModels(data.available ?? [])
      })
      .catch(() => undefined)
  }, [])

  const selectModel = async (model: Model) => {
    if (model.id === current?.id) {
      setOpen(false)
      return
    }

    setSwitching(true)
    try {
      const response = await fetch(`${SERVER_URL}/api/model`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model_id: model.id }),
      })
      const data = await response.json()
      if (!response.ok || data.status !== 'ok') throw new Error(data.message)
      setCurrent({ id: data.current_model, label: data.label })
      setOpen(false)
    } catch (error) {
      console.warn('[ChatModelPicker] Não foi possível trocar o modelo.', error)
    } finally {
      setSwitching(false)
    }
  }

  return (
    <div
      onBlur={event =>
        closeMenuOnFocusLeave(event.currentTarget, event.relatedTarget, () => setOpen(false))
      }
      style={{ position: 'relative' }}
    >
      <button
        type="button"
        onClick={() => setOpen(value => !value)}
        disabled={switching || models.length === 0}
        aria-haspopup="listbox"
        aria-expanded={open}
        style={{
          display: 'flex', alignItems: 'center', gap: 7,
          padding: '7px 10px', borderRadius: 9,
          background: open ? T.s3 : T.s2,
          border: `1px solid ${open ? T.borderV : T.border}`,
          color: T.t1, cursor: switching ? 'wait' : 'pointer',
          fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 600,
          transition: 'all 0.2s',
        }}
      >
        {switching ? 'Trocando modelo...' : (current?.label ?? 'Carregando modelo...')}
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ color: T.t2, transform: open ? 'rotate(180deg)' : 'none', transition: 'transform 0.2s' }}>
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>

      {open && (
        <div role="listbox" aria-label="Escolher modelo" style={{
          position: 'absolute', bottom: 'calc(100% + 10px)', right: -48, minWidth: 220,
          padding: 5, borderRadius: 11, zIndex: 30,
          background: themeKey.startsWith('dark') ? 'rgba(24,24,27,0.96)' : 'rgba(255,255,255,0.97)',
          border: `1px solid ${T.border}`, boxShadow: '0 12px 32px rgba(0,0,0,0.24)',
          backdropFilter: 'blur(20px)', WebkitBackdropFilter: 'blur(20px)', transformOrigin: 'bottom right',
        }}>
          <div style={{ padding: '6px 8px 7px', color: T.t4, fontFamily: T.sans, fontSize: 'calc(10px * var(--ui-scale, 1))', letterSpacing: '0.08em' }}>
            Escolha como o Nexus responde
          </div>
          {models.map(model => {
            const selected = model.id === current?.id
            return (
              <button
                key={model.id}
                type="button"
                role="option"
                aria-selected={selected}
                onClick={() => selectModel(model)}
                style={{
                  width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12,
                  padding: '9px 10px', borderRadius: 7, border: 'none', textAlign: 'left', cursor: 'pointer',
                  background: selected ? T.violetG : 'transparent', color: selected ? T.t1 : T.t2,
                  fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: selected ? 600 : 400,
                }}
              >
                {model.label}
                {selected && <span aria-hidden="true" style={{ color: T.violet2 }}>✓</span>}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
