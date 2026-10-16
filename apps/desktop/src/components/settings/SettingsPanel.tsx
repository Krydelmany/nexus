import { useEffect, useState } from 'react'
import type { DeviceAppearance, DeviceBackground, DeviceSettingsPayload } from 'shared-types'
import { useTheme } from '../../contexts/ThemeContext'
import { THEMES } from '../../themes'
import type { ThemeKey } from '../../themes'
import { LlmProviderSettings } from './LlmProviderSettings'
import { requestDeviceSettings, updateDeviceSettings, type DeviceSettingsPatch } from './deviceSettingsApi'
import './settings.css'

const THEME_ORDER: ThemeKey[] = ['dark-ios', 'light-ios', 'dark-mono', 'light-mono']

const THEME_COPY: Record<ThemeKey, { title: string; detail: string }> = {
  'dark-ios': { title: 'Escuro', detail: 'Grafite com o azul da marca' },
  'light-ios': { title: 'Claro', detail: 'Claro com o azul da marca' },
  'dark-mono': { title: 'Mono escuro', detail: 'Escuro, sem cor de destaque' },
  'light-mono': { title: 'Mono claro', detail: 'Claro, sem cor de destaque' },
}

const BACKGROUND_OPTIONS: Array<{ value: DeviceBackground; label: string }> = [
  { value: 'plain', label: 'Liso' },
  { value: 'aurora', label: 'Aurora' },
  { value: 'dots', label: 'Pontos' },
]

const APPEARANCE_OPTIONS: Array<{ value: DeviceAppearance; label: string }> = [
  { value: 'follow', label: 'Igual ao desktop' },
  { value: 'light', label: 'Claro' },
  { value: 'dark', label: 'Escuro' },
]

function Switch({ checked, label, disabled, onChange }: {
  checked: boolean
  label: string
  disabled?: boolean
  onChange: (next: boolean) => void
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      className="settings-switch"
      onClick={() => onChange(!checked)}
    >
      <span className="settings-switch__thumb" />
    </button>
  )
}

/** Miniatura do tema: fundo, barra lateral e um botão no acento do próprio tema. */
function ThemePreview({ themeKey }: { themeKey: ThemeKey }) {
  const theme = THEMES[themeKey]
  const light = themeKey.startsWith('light')
  return (
    <span className="settings-theme__preview" style={{ background: theme.bg }} aria-hidden="true">
      <span className="settings-theme__sidebar" style={{ background: light ? 'rgba(0,0,0,0.05)' : 'rgba(255,255,255,0.05)' }}>
        <i style={{ background: theme.violetG }} />
        <i style={{ background: light ? 'rgba(0,0,0,0.08)' : 'rgba(255,255,255,0.08)' }} />
        <i style={{ background: light ? 'rgba(0,0,0,0.08)' : 'rgba(255,255,255,0.08)' }} />
      </span>
      <span className="settings-theme__content">
        <i style={{ background: light ? 'rgba(0,0,0,0.12)' : 'rgba(255,255,255,0.14)', width: '70%' }} />
        <i style={{ background: light ? 'rgba(0,0,0,0.07)' : 'rgba(255,255,255,0.08)', width: '48%' }} />
        <b style={{ background: theme.violet }} />
      </span>
    </span>
  )
}

// Em "Igual ao desktop", o modo é o do tema que está aberto agora (o Core pode estar
// um passo atrás até receber o aviso do desktop).
function modeLabel(settings: DeviceSettingsPayload, desktopMode: 'light' | 'dark'): string {
  const current = settings.appearance === 'follow' ? desktopMode : settings.mode
  const mode = current === 'light' ? 'claro' : 'escuro'
  return settings.appearance === 'follow' ? `Agora em modo ${mode}, acompanhando o desktop.` : `Sempre em modo ${mode}.`
}

type DeviceState =
  | { phase: 'loading' }
  | { phase: 'offline' }
  | { phase: 'ready'; settings: DeviceSettingsPayload; saving: boolean; error: string | null }

function DeviceSection({ showPreviewGrid, onShowPreviewGridChange }: {
  showPreviewGrid: boolean
  onShowPreviewGridChange: (enabled: boolean) => void
}) {
  const [state, setState] = useState<DeviceState>({ phase: 'loading' })
  const { themeKey } = useTheme()
  const desktopMode = themeKey.startsWith('dark') ? 'dark' : 'light'

  useEffect(() => {
    const controller = new AbortController()
    requestDeviceSettings(controller.signal)
      .then(settings => setState({ phase: 'ready', settings, saving: false, error: null }))
      .catch(() => { if (!controller.signal.aborted) setState({ phase: 'offline' }) })
    return () => controller.abort()
  }, [])

  const change = async (patch: DeviceSettingsPatch) => {
    if (state.phase !== 'ready') return
    const previous = state.settings
    // Otimista: a tela responde na hora; se o Core recusar, volta e explica.
    const optimistic = { ...previous, ...patch }
    if (patch.appearance && patch.appearance !== 'follow') optimistic.mode = patch.appearance
    if (patch.appearance === 'follow') optimistic.mode = previous.desktop_mode
    setState({ phase: 'ready', settings: optimistic, saving: true, error: null })
    try {
      const settings = await updateDeviceSettings(patch)
      setState({ phase: 'ready', settings, saving: false, error: null })
    } catch (error) {
      setState({ phase: 'ready', settings: previous, saving: false, error: error instanceof Error ? error.message : 'Não foi possível salvar.' })
    }
  }

  const ready = state.phase === 'ready'
  const settings = ready ? state.settings : null

  return (
    <section className="settings-section" aria-labelledby="settings-device">
      <h2 id="settings-device" className="settings-section__title">Dispositivo</h2>
      <p className="settings-section__lead">Como a tela de toque se apresenta.</p>

      <div className="settings-group">
        <div className="settings-row settings-row--stack">
          <div className="settings-row__text">
            <span className="settings-row__label" id="device-appearance">Fundo e cores</span>
            <span className="settings-row__hint">
              {settings ? modeLabel(settings, desktopMode) : 'Claro, escuro ou igual ao desktop.'}
              {' '}No claro, Mídia, Clima e skins mantêm as próprias cores.
            </span>
          </div>
          <div className="settings-seg" role="radiogroup" aria-labelledby="device-appearance">
            {APPEARANCE_OPTIONS.map(option => (
              <button
                key={option.value}
                type="button"
                role="radio"
                aria-checked={settings?.appearance === option.value}
                disabled={!ready}
                className="settings-seg__option"
                onClick={() => { if (settings?.appearance !== option.value) void change({ appearance: option.value }) }}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>

        <div className="settings-row settings-row--stack">
          <div className="settings-row__text">
            <span className="settings-row__label" id="device-background">Estilo do fundo</span>
            <span className="settings-row__hint">Vale para o modo claro e o escuro.</span>
          </div>
          <div className="settings-seg" role="radiogroup" aria-labelledby="device-background">
            {BACKGROUND_OPTIONS.map(option => (
              <button
                key={option.value}
                type="button"
                role="radio"
                aria-checked={settings?.background === option.value}
                disabled={!ready}
                className="settings-seg__option"
                onClick={() => { if (settings?.background !== option.value) void change({ background: option.value }) }}
              >
                <span className={`settings-bg-swatch settings-bg-swatch--${option.value}`} aria-hidden="true" />
                {option.label}
              </button>
            ))}
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-row__text">
            <span className="settings-row__label">Escurecer à noite</span>
            <span className="settings-row__hint">Das 22h às 6h a tela fica mais escura, para não incomodar num quarto escuro.</span>
          </div>
          <Switch
            checked={settings?.night_dim ?? false}
            label="Escurecer o dispositivo à noite"
            disabled={!ready}
            onChange={nightDim => void change({ night_dim: nightDim })}
          />
        </div>

        <div className="settings-row">
          <div className="settings-row__text">
            <span className="settings-row__label">Luz de atividade</span>
            <span className="settings-row__hint">Uma luz suave nas bordas enquanto o Nexus trabalha.</span>
          </div>
          <Switch
            checked={settings?.aura ?? true}
            label="Luz de atividade no dispositivo"
            disabled={!ready}
            onChange={aura => void change({ aura })}
          />
        </div>

        <div className="settings-row">
          <div className="settings-row__text">
            <span className="settings-row__label">Grade na prévia</span>
            <span className="settings-row__hint">Mostra as células do layout na miniatura da barra lateral.</span>
          </div>
          <Switch
            checked={showPreviewGrid}
            label="Mostrar grade na prévia do dispositivo"
            onChange={onShowPreviewGridChange}
          />
        </div>
      </div>

      {state.phase === 'offline' && (
        <p className="settings-note">Conecte o Nexus Core para mudar as opções do dispositivo.</p>
      )}
      {ready && state.error && <p className="settings-note settings-note--error" role="alert">{state.error}</p>}
    </section>
  )
}

export function SettingsPanel({
  showPreviewGrid,
  onShowPreviewGridChange,
}: {
  showPreviewGrid: boolean
  onShowPreviewGridChange: (enabled: boolean) => void
}) {
  const { themeKey, setThemeKey } = useTheme()

  return (
    <main className="settings-page nscroll">
      <div className="settings-page__inner">
        <header className="settings-header">
          <h1>Configurações</h1>
          <p>Ajuste como o Nexus aparece aqui e no dispositivo.</p>
        </header>

        <section className="settings-section" aria-labelledby="settings-appearance">
          <h2 id="settings-appearance" className="settings-section__title">Aparência deste computador</h2>
          <div className="settings-themes" role="radiogroup" aria-labelledby="settings-appearance">
            {THEME_ORDER.map(key => (
              <button
                key={key}
                type="button"
                role="radio"
                aria-checked={key === themeKey}
                className="settings-theme"
                onClick={() => setThemeKey(key)}
              >
                <ThemePreview themeKey={key} />
                <span className="settings-theme__name">{THEME_COPY[key].title}</span>
                <span className="settings-theme__detail">{THEME_COPY[key].detail}</span>
              </button>
            ))}
          </div>
        </section>

        <DeviceSection showPreviewGrid={showPreviewGrid} onShowPreviewGridChange={onShowPreviewGridChange} />

        <LlmProviderSettings />
      </div>
    </main>
  )
}
