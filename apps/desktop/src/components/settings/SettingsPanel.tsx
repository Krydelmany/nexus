import { useTheme } from '../../contexts/ThemeContext'
import { THEMES } from '../../themes'
import type { ThemeKey } from '../../themes'
import { LlmProviderSettings } from './LlmProviderSettings'

export function SettingsPanel({
  showPreviewGrid,
  onShowPreviewGridChange,
}: {
  showPreviewGrid: boolean
  onShowPreviewGridChange: (enabled: boolean) => void
}) {
  const { T, themeKey, setThemeKey } = useTheme()

  return (
    <main className="nscroll" style={{ flex: 1, overflowY: 'auto', padding: '48px clamp(28px, 7vw, 96px)' }}>
      <div style={{ maxWidth: 680 }}>
        <div style={{ fontFamily: T.sans, fontSize: 'calc(28px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1, letterSpacing: '-0.02em' }}>
          Configurações
        </div>
        <p style={{ margin: '8px 0 32px', fontFamily: T.sans, fontSize: 'calc(14px * var(--ui-scale, 1))', color: T.t2, lineHeight: 1.5 }}>
          Ajuste como o Nexus aparece e se comporta neste computador.
        </p>

        <section>
          <h2 style={{ margin: '0 0 10px', fontFamily: T.sans, fontSize: 'calc(14px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1 }}>
            Prévia do dispositivo
          </h2>
          <div style={{ background: T.s2, border: `1px solid ${T.border}`, borderRadius: 12, padding: '16px 18px', display: 'flex', alignItems: 'center', gap: 18 }}>
            <div style={{ flex: 1 }}>
              <div style={{ fontFamily: T.sans, fontSize: 'calc(14px * var(--ui-scale, 1))', fontWeight: 500, color: T.t1 }}>
                Mostrar grade na prévia
              </div>
              <div style={{ marginTop: 3, fontFamily: T.sans, fontSize: 'calc(12px * var(--ui-scale, 1))', color: T.t2, lineHeight: 1.4 }}>
                Exibe as células do layout na miniatura do dispositivo, na barra lateral.
              </div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={showPreviewGrid}
              aria-label="Mostrar grade na prévia do dispositivo"
              onClick={() => onShowPreviewGridChange(!showPreviewGrid)}
              style={{
                width: 46, height: 26, padding: 3, flexShrink: 0, borderRadius: 999,
                background: showPreviewGrid ? T.violet : T.s4,
                border: `1px solid ${showPreviewGrid ? T.borderV : T.border}`,
                cursor: 'pointer', transition: 'all 0.2s',
              }}
            >
              <span style={{
                display: 'block', width: 18, height: 18, borderRadius: '50%', background: '#fff',
                transform: showPreviewGrid ? 'translateX(20px)' : 'translateX(0)',
                transition: 'transform 0.2s cubic-bezier(0.16, 1, 0.3, 1)', boxShadow: '0 1px 3px rgba(0,0,0,0.3)',
              }} />
            </button>
          </div>
        </section>

        <LlmProviderSettings />

        <section style={{ marginTop: 32 }}>
          <h2 style={{ margin: '0 0 10px', fontFamily: T.sans, fontSize: 'calc(14px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1 }}>
            Aparência desktop
          </h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 10 }}>
            {(Object.keys(THEMES) as ThemeKey[]).map(key => {
              const theme = THEMES[key]
              const selected = key === themeKey
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setThemeKey(key)}
                  aria-pressed={selected}
                  style={{
                    padding: 14, borderRadius: 11, textAlign: 'left', cursor: 'pointer',
                    background: selected ? T.violetG : T.s2,
                    border: `1px solid ${selected ? T.borderV : T.border}`,
                    color: T.t1, fontFamily: T.sans,
                  }}
                >
                  <span style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
                    <span style={{ width: 18, height: 18, borderRadius: '50%', background: key.startsWith('dark') ? '#242423' : '#FAF9F5', border: `2px solid ${theme.violet2}`, boxShadow: selected ? `0 0 10px ${theme.violet2}` : 'none' }} />
                    <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 600 }}>{theme.name}</span>
                  </span>
                  <span style={{ display: 'block', marginTop: 7, color: T.t2, fontSize: 'calc(11px * var(--ui-scale, 1))' }}>
                    {key.startsWith('dark') ? 'Modo escuro' : 'Modo claro'} · {key.includes('ios') ? 'Nexus' : 'Mono'}
                  </span>
                </button> 
              )  
            })}
          </div>
            <h2 style={{ margin: '0 0 10px', fontFamily: T.sans, fontSize: 'calc(14px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1 }}>
            Aparência device
            </h2>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 10 }}></div>
        </section>
      </div>
    </main>
  )
}
