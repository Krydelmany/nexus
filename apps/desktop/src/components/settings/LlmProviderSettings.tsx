import { useCallback, useEffect, useRef, useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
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
    <section style={{ marginTop: 32 }}>
      <h2 style={{ margin: '0 0 10px', fontFamily: T.sans, fontSize: 'calc(14px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1 }}>
        Modelo de IA
      </h2>

      {loadState === 'error' ? (
        <div style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 12, padding: '16px 18px' }}>
          <div style={{ fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', color: T.t2 }}>
            {message ?? 'Não foi possível carregar os providers.'}
          </div>
          <button
            type="button"
            onClick={() => { setLoadState('loading'); setRetryKey(key => key + 1) }}
            style={{ marginTop: 10, padding: '7px 12px', borderRadius: 9, background: T.s3, border: `1px solid ${T.border}`, color: T.t1, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', cursor: 'pointer' }}
          >
            Tentar novamente
          </button>
        </div>
      ) : (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 10 }}>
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
                  style={{
                    padding: 14, borderRadius: 11, textAlign: 'left',
                    cursor: disabled ? 'not-allowed' : 'pointer',
                    background: selected ? T.violetG : T.s2,
                    border: `1px solid ${selected ? T.borderV : T.border}`,
                    color: disabled ? T.t3 : T.t1, fontFamily: T.sans,
                    opacity: provider.available ? 1 : 0.6,
                  }}
                >
                  <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                    <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 600 }}>
                      {provider.label}
                    </span>
                    {selected && <span aria-hidden="true" style={{ color: T.violet2 }}>✓</span>}
                  </span>
                  <span style={{ display: 'block', marginTop: 7, color: T.t2, fontSize: 'calc(11px * var(--ui-scale, 1))' }}>
                    {busy ? 'Trocando...'
                      : provider.available ? `Padrão: ${provider.defaultModel}`
                        : 'API key ausente no Core'}
                  </span>
                </button>
              )
            })}
          </div>

          {loadState === 'loading' && !settings && (
            <div style={{ marginTop: 10, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t3 }}>
              Carregando providers...
            </div>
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
