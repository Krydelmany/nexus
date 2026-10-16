import { useCallback, useEffect, useRef, useState } from 'react'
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

const CHEVRON = (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M6 9l6 6 6-6" />
  </svg>
)

function OfflineChatModelPicker() {
  const label = 'Modelo indisponível'
  return (
    <div className="chat-model">
      <button
        type="button"
        className="chat-model__button"
        disabled
        aria-haspopup="listbox"
        aria-expanded={false}
        aria-label={`Modelo: ${label}`}
        title={label}
      >
        {label}
        {CHEVRON}
      </button>
    </div>
  )
}

function ConnectedChatModelPicker() {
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
      ? 'Carregando modelo…'
      : loadState === 'error'
        ? 'Falha ao carregar modelo'
        : switching
          ? 'Trocando modelo…'
          : (current?.label ?? 'Modelo indisponível')

  return (
    <div
      className="chat-model"
      onBlur={event => closeMenuOnFocusLeave(event.currentTarget, event.relatedTarget, () => setOpen(false))}
    >
      <button
        type="button"
        className="chat-model__button"
        onClick={() => setOpen(value => !value)}
        disabled={disabled}
        aria-busy={switching || undefined}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`Modelo: ${label}${providerLabel ? ` (${providerLabel})` : ''}`}
        title={errorMessage ?? (providerLabel ? `${providerLabel} · ${label}` : label)}
      >
        {label}
        {CHEVRON}
      </button>

      {loadState === 'error' && (
        <button type="button" className="chat-model__retry" onClick={retry}>
          Tentar novamente
        </button>
      )}

      {open && (
        <div role="listbox" aria-label="Escolher modelo" className="chat-menu chat-menu--models">
          <div className="chat-menu__title">
            <div>Escolha como o Nexus responde</div>
            <div className="chat-menu__hint" data-model-provider={providerLabel ?? 'unknown'}>
              {providerLabel ? `Provider: ${providerLabel}` : 'Provider não informado'}
              {fallbackProviderLabel ? ` · Fallback: ${fallbackProviderLabel}` : ''}
            </div>
          </div>
          {errorMessage && <div role="alert" className="chat-menu__alert">{errorMessage}</div>}
          {models.map(model => {
            const selected = model.id === current?.id
            return (
              <button
                key={model.id} type="button" role="option" aria-selected={selected}
                className="chat-menu__item"
                disabled={switching} onClick={() => selectModel(model)}
              >
                {model.label}
                {selected && <span aria-hidden="true" className="chat-menu__check">✓</span>}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
