import { useCallback, useEffect, useRef, useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { Skeleton, SkeletonRegion } from '../shared/Skeleton'
import {
  changeProvider,
  loadProviders,
  type LlmProvider,
  type ProviderSettings,
} from './providerApi'

type LoadState = 'loading' | 'ready' | 'error'

export function LlmProviderSettings() {
  const { T } = useTheme()
  const [settings, setSettings] = useState<ProviderSettings | null>(null)
  const [loadState, setLoadState] = useState<LoadState>('loading')
  const [switching, setSwitching] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [retryKey, setRetryKey] = useState(0)
  const requestRef = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    loadProviders(controller.signal)
      .then(next => {
        if (controller.signal.aborted) return
        setSettings(next)
        setLoadState('ready')
        setMessage(null)
      })
      .catch(error => {
        if (controller.signal.aborted) return
        console.warn('[LlmProviderSettings] Não foi possível carregar os providers.', error)
        setLoadState('error')
        setMessage('Não foi possível carregar os providers.')
      })
    return () => controller.abort()
  }, [retryKey])

  useEffect(() => () => requestRef.current?.abort(), [])

  const select = useCallback(async (provider: LlmProvider) => {
    if (!provider.available || provider.id === settings?.current || switching) return
    const controller = new AbortController()
    requestRef.current = controller
    setSwitching(provider.id)
    setMessage(null)
    try {
      const confirmed = await changeProvider(provider.id, controller.signal)
      setSettings(prev => prev ? {
        ...prev,
        current: confirmed.id,
        currentLabel: confirmed.label,
        currentModel: confirmed.currentModel,
      } : prev)
    } catch (error) {
      if (controller.signal.aborted) return
      console.warn('[LlmProviderSettings] Não foi possível trocar o provider.', error)
      setMessage(error instanceof Error ? error.message : 'Não foi possível trocar o provider.')
    } finally {
      if (!controller.signal.aborted) setSwitching(null)
    }
  }, [settings?.current, switching])

  return (
    <section className="settings-section" aria-labelledby="settings-model">
      <h2 id="settings-model" className="settings-section__title">Modelo de IA</h2>
      <p className="settings-section__lead">Quem responde no chat do Assistente.</p>

      {loadState === 'error' ? (
        <div className="settings-group settings-row settings-row--stack">
          <div className="settings-row__hint" style={{ flex: 1 }}>
            {message ?? 'Não foi possível carregar os providers.'}
          </div>
          <button
            type="button"
            onClick={() => { setLoadState('loading'); setRetryKey(key => key + 1) }}
            className="nx-btn nx-btn--soft"
            style={{ marginTop: 12 }}
          >
            Tentar novamente
          </button>
        </div>
      ) : (
        <>
          <div className="settings-choices">
            {(settings?.providers ?? []).map(provider => {
              const selected = provider.id === settings?.current
              const busy = switching === provider.id
              const disabled = !provider.available || busy || switching !== null
              return (
                <button
                  key={provider.id}
                  type="button"
                  onClick={() => select(provider)}
                  disabled={disabled}
                  aria-pressed={selected}
                  title={provider.available ? provider.label : 'Configure a API key no .env do Core'}
                  className="settings-choice"
                >
                  <span className="settings-choice__name">
                    {provider.label}
                    {selected && <span aria-hidden="true" className="settings-choice__check">✓</span>}
                  </span>
                  <span className="settings-choice__detail">
                    {busy ? 'Trocando…'
                      : provider.available ? `Padrão: ${provider.defaultModel}`
                        : 'API key ausente no Core'}
                  </span>
                </button>
              )
            })}
          </div>

          {loadState === 'loading' && !settings && (
            <SkeletonRegion label="Carregando provedores">
              <div className="settings-choices">
                {[0, 1].map(index => <Skeleton key={index} height={64} radius={12} />)}
              </div>
            </SkeletonRegion>
          )}

          {settings && (
            <div style={{ marginTop: 10, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t2, lineHeight: 1.5 }}>
              Ativo: <strong style={{ color: T.t1 }}>{settings.currentLabel}</strong>
              {settings.currentModel ? ` · ${settings.currentModelLabel || settings.currentModel}` : ''}
              <br />
              A troca vale até reiniciar o Core e exige a API key no <code>.env</code> (Gemini e/ou OpenCode Go).
            </div>
          )}

          {message && (
            <div role="alert" style={{ marginTop: 8, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.amber, lineHeight: 1.4 }}>
              {message}
            </div>
          )}
        </>
      )}
    </section>
  )
}
