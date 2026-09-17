import { useCallback, useEffect, useRef, useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { changeChatModel, loadChatModels, type ChatModel } from './chatModelApi'
import { PROVIDER_CHANGED_EVENT } from '../settings/providerApi'
import { closeMenuOnFocusLeave } from './focusBoundary'
import {
  cancelLatestRequest,
  executeLatestModelSwitch,
} from './modelRequestGuard'

type LoadState = 'loading' | 'ready' | 'error' | 'offline'

export function ChatModelPicker({ connected = true }: { connected?: boolean }) {
  return connected ? <ConnectedChatModelPicker /> : <OfflineChatModelPicker />
}

function OfflineChatModelPicker() {
  const { T } = useTheme()
  const label = 'Modelo indisponível'
  return (
    <div style={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 6 }}>
      <button
        type="button"
        disabled
        aria-haspopup="listbox"
        aria-expanded={false}
        aria-label={`Modelo: ${label}`}
        title={label}
        style={{
          display: 'flex', alignItems: 'center', gap: 6,
          padding: '7px 10px', borderRadius: 10,
          background: T.s2, border: `1px solid ${T.border}`,
          color: T.t3, cursor: 'not-allowed',
          fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600,
          transition: 'all 0.2s',
        }}
      >
        {label}
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ color: 'inherit', transition: 'transform 0.2s' }}>
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
    </div>
  )
}

function ConnectedChatModelPicker() {
  const { T, themeKey } = useTheme()
  const [current, setCurrent] = useState<ChatModel | null>(null)
  const [models, setModels] = useState<ChatModel[]>([])
  const [providerLabel, setProviderLabel] = useState<string | null>(null)
  const [fallbackProviderLabel, setFallbackProviderLabel] = useState<string | null>(null)
  const [open, setOpen] = useState(false)
  const [switching, setSwitching] = useState(false)
  const [loadState, setLoadState] = useState<LoadState>('loading')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [retryKey, setRetryKey] = useState(0)
  const switchControllerRef = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    loadChatModels(controller.signal)
      .then(({ current: nextCurrent, models: nextModels, provider, fallbackProviderLabel: nextFallback }) => {
        if (controller.signal.aborted) return
        setCurrent(nextCurrent)
        setModels(nextModels)
        setProviderLabel(provider?.label ?? null)
        setFallbackProviderLabel(nextFallback)
        setLoadState('ready')
      })
      .catch(error => {
        if (controller.signal.aborted) return
        console.warn('[ChatModelPicker] Não foi possível carregar os modelos.', error)
        setLoadState('error')
        setErrorMessage('Não foi possível carregar os modelos.')
    })
    return () => controller.abort()
  }, [retryKey])

  useEffect(() => () => cancelLatestRequest(switchControllerRef), [])

  // A troca de provider (tela de Configurações) muda o catálogo de modelos —
  // recarrega para não exibir modelos do provider antigo.
  useEffect(() => {
    const onProviderChanged = () => setRetryKey(key => key + 1)
    window.addEventListener(PROVIDER_CHANGED_EVENT, onProviderChanged)
    return () => window.removeEventListener(PROVIDER_CHANGED_EVENT, onProviderChanged)
  }, [])

  const retry = useCallback(() => {
    setLoadState('loading')
    setErrorMessage(null)
    setRetryKey(key => key + 1)
  }, [])

  const selectModel = async (model: ChatModel) => {
    if (model.id === current?.id) {
      setOpen(false)
      return
    }
    setErrorMessage(null)
    await executeLatestModelSwitch({
      slot: switchControllerRef,
      isConnected: () => true,
      request: signal => changeChatModel(model.id, signal),
      onConfirmed: confirmed => {
        setCurrent(confirmed)
        setOpen(false)
      },
      onError: error => {
        console.warn('[ChatModelPicker] Não foi possível trocar o modelo.', error)
        setErrorMessage('Não foi possível trocar o modelo. O modelo anterior foi mantido.')
      },
      onSwitchingChange: setSwitching,
    })
  }

  const disabled = loadState !== 'ready' || switching || models.length === 0
  const label = loadState === 'loading'
      ? 'Carregando modelo...'
      : loadState === 'error'
        ? 'Falha ao carregar modelo'
        : switching
          ? 'Trocando modelo...'
          : (current?.label ?? 'Modelo indisponível')

  return (
    <div
      onBlur={event => closeMenuOnFocusLeave(event.currentTarget, event.relatedTarget, () => setOpen(false))}
      style={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 6 }}
    >
      <button
        type="button"
        onClick={() => setOpen(value => !value)}
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`Modelo: ${label}${providerLabel ? ` (${providerLabel})` : ''}`}
        title={errorMessage ?? (providerLabel ? `${providerLabel} · ${label}` : label)}
        style={{
          display: 'flex', alignItems: 'center', gap: 6,
          padding: '7px 10px', borderRadius: 10,
          background: open ? T.s3 : T.s2,
          border: `1px solid ${open ? T.borderV : T.border}`,
          color: disabled ? T.t3 : T.t1,
          cursor: switching ? 'wait' : disabled ? 'not-allowed' : 'pointer',
          fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', fontWeight: 600,
          transition: 'all 0.2s',
        }}
      >
        {label}
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ color: 'inherit', transform: open ? 'rotate(180deg)' : 'none', transition: 'transform 0.2s' }}>
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>

      {loadState === 'error' && (
        <button type="button" onClick={retry} style={{ border: 'none', background: 'transparent', color: T.t2, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', cursor: 'pointer', padding: 6 }}>
          Tentar novamente
        </button>
      )}

      {open && (
        <div role="listbox" aria-label="Escolher modelo" style={{
          position: 'absolute', bottom: 'calc(100% + 8px)', right: -48, minWidth: 220,
          padding: 6, borderRadius: 12, zIndex: 30,
          background: themeKey.startsWith('dark') ? 'rgba(24,24,27,0.98)' : 'rgba(255,255,255,0.98)',
          border: `1px solid ${T.border}`, boxShadow: '0 12px 32px rgba(0,0,0,0.24)',
          transformOrigin: 'bottom right',
        }}>
          <div style={{ padding: '6px 8px 8px', color: T.t3, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))' }}>
            <div>Escolha como o Nexus responde</div>
            <div data-model-provider={providerLabel ?? 'unknown'} style={{ marginTop: 4, color: T.t2 }}>
              {providerLabel ? `Provider: ${providerLabel}` : 'Provider não informado'}
              {fallbackProviderLabel ? ` · Fallback: ${fallbackProviderLabel}` : ''}
            </div>
          </div>
          {errorMessage && <div role="alert" style={{ padding: '6px 8px 8px', color: T.amber, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', lineHeight: 1.4 }}>{errorMessage}</div>}
          {models.map(model => {
            const selected = model.id === current?.id
            return (
              <button
                key={model.id} type="button" role="option" aria-selected={selected}
                disabled={switching} onClick={() => selectModel(model)}
                style={{
                  width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12,
                  padding: '9px 10px', borderRadius: 10, border: 'none', textAlign: 'left', cursor: switching ? 'wait' : 'pointer',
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
