import { useEffect, useMemo, useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { SERVER_URL } from '../../config'
import type {
  AgeRange,
  InteractionStyle,
  TechFamiliarity,
  UserProfile,
  VisualNeeds,
} from '../../types/desktop'

interface UserProfileModalProps {
  open: boolean
  onClose: () => void
  profiles: UserProfile[]
  activeProfileId: string | null
  onSetActive: (id: string) => Promise<void>
  onUpsert: (profile: UserProfile) => Promise<void>
  onRemove: (id: string) => Promise<void>
}

type RadioOption<T extends string> = { value: T; label: string }

const AGE_OPTIONS: RadioOption<AgeRange>[] = [
  { value: 'child', label: 'Criança' },
  { value: 'teen', label: 'Adolescente' },
  { value: 'adult', label: 'Adulto' },
  { value: 'elderly', label: 'Idoso' },
]

const VISUAL_OPTIONS: RadioOption<VisualNeeds>[] = [
  { value: 'standard', label: 'Padrão' },
  { value: 'low_vision', label: 'Baixa visão' },
  { value: 'high_contrast', label: 'Alto contraste' },
]

const TECH_OPTIONS: RadioOption<TechFamiliarity>[] = [
  { value: 'low', label: 'Baixa' },
  { value: 'medium', label: 'Média' },
  { value: 'high', label: 'Alta' },
]

const STYLE_OPTIONS: RadioOption<InteractionStyle>[] = [
  { value: 'playful', label: 'Divertido' },
  { value: 'balanced', label: 'Equilibrado' },
  { value: 'minimal', label: 'Minimalista' },
]

const AGE_ICON: Record<AgeRange, React.ReactNode> = {
  child: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
      <path d="M12 14v4" />
      <path d="M10 16h4" />
    </svg>
  ),
  teen: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
      <path d="M14.5 4.5l1-1" />
      <path d="M17 7l1-1" />
    </svg>
  ),
  adult: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
    </svg>
  ),
  elderly: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
      <path d="M8 11h8" />
    </svg>
  ),
}

function emptyProfile(): UserProfile {
  return {
    id: '',
    name: '',
    age_range: 'adult',
    visual_needs: 'standard',
    tech_familiarity: 'medium',
    interaction_style: 'balanced',
    context: '',
    notes: '',
  }
}

function slugify(name: string): string {
  const base = name
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
  return base || `perfil-${Date.now().toString(36)}`
}

export function UserProfileModal({
  open,
  onClose,
  profiles,
  activeProfileId,
  onSetActive,
  onUpsert,
  onRemove,
}: UserProfileModalProps) {
  const { T, themeKey } = useTheme()
  const [selectedId, setSelectedId] = useState<string | null>(activeProfileId)
  const [draft, setDraft] = useState<UserProfile>(emptyProfile)
  const [isNew, setIsNew] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Tokens de tema derivados do rascunho — mesma fonte do config_update real
  // (profile_theme.derive_theme_tokens via /api/user_profile/preview_theme).
  const [previewTokens, setPreviewTokens] = useState<Record<string, string>>({})

  useEffect(() => {
    if (!open) return
    let cancelled = false
    fetch(`${SERVER_URL}/api/user_profile/preview_theme`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        age_range: draft.age_range,
        visual_needs: draft.visual_needs,
        tech_familiarity: draft.tech_familiarity,
        interaction_style: draft.interaction_style,
      }),
    })
      .then(r => r.json())
      .then(d => { if (!cancelled) setPreviewTokens(d.tokens ?? {}) })
      .catch(() => { if (!cancelled) setPreviewTokens({}) })
    return () => { cancelled = true }
  }, [open, draft.age_range, draft.visual_needs, draft.tech_familiarity, draft.interaction_style])

  const selectedProfile = useMemo(
    () => profiles.find(p => p.id === selectedId) ?? null,
    [profiles, selectedId],
  )

  useEffect(() => {
    if (!open) return
    if (activeProfileId && !selectedId) setSelectedId(activeProfileId)
  }, [open, activeProfileId, selectedId])

  useEffect(() => {
    if (isNew) return
    if (selectedProfile) setDraft(selectedProfile)
    else setDraft(emptyProfile())
  }, [selectedProfile, isNew])

  if (!open) return null

  const handleSelect = (id: string) => {
    setSelectedId(id)
    setIsNew(false)
    setError(null)
  }

  const handleNew = () => {
    setIsNew(true)
    setSelectedId(null)
    setError(null)
    setDraft(emptyProfile())
  }

  const handleField = <K extends keyof UserProfile>(key: K, value: UserProfile[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }))
  }

  const handleSave = async () => {
    setError(null)
    if (!draft.name.trim()) {
      setError('Nome é obrigatório')
      return
    }
    setBusy(true)
    try {
      const id = draft.id || slugify(draft.name)
      const profile: UserProfile = { ...draft, id, name: draft.name.trim() }
      await onUpsert(profile)
      setSelectedId(id)
      setIsNew(false)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const handleSetActive = async () => {
    if (!selectedProfile) return
    setBusy(true)
    setError(null)
    try {
      await onSetActive(selectedProfile.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const handleRemove = async () => {
    if (!selectedProfile) return
    if (selectedProfile.id === activeProfileId) {
      setError('Não é possível excluir o perfil ativo. Troque o perfil ativo primeiro.')
      return
    }
    if (!confirm(`Excluir o perfil "${selectedProfile.name}"?`)) return
    setBusy(true)
    setError(null)
    try {
      await onRemove(selectedProfile.id)
      setSelectedId(activeProfileId)
      setIsNew(false)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const isActive = !!selectedProfile && selectedProfile.id === activeProfileId
  const showForm = isNew || !!selectedProfile

  return (
    <div
      style={{
        position: 'fixed', inset: 0, zIndex: 50,
        background: 'rgba(0,0,0,0.5)',
        backdropFilter: 'blur(4px)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        padding: 24,
      }}
      onClick={onClose}
    >
      <div
        onClick={e => e.stopPropagation()}
        style={{
          width: '100%', maxWidth: 880,
          background: themeKey.startsWith('dark') ? 'rgba(0,0,0,0.85)' : 'rgba(255,255,255,0.9)',
          backdropFilter: 'blur(32px)',
          WebkitBackdropFilter: 'blur(32px)',
          border: `1px solid ${T.spec}`,
          borderRadius: 16,
          boxShadow: '0 24px 64px rgba(0,0,0,0.4), 0 0 0 1px rgba(255,255,255,0.05)',
          display: 'flex', flexDirection: 'column',
          maxHeight: '90vh', overflow: 'hidden',
        }}
      >
        {/* Header */}
        <div style={{
          padding: '16px 20px',
          borderBottom: `1px solid ${T.border}`,
          display: 'flex', alignItems: 'center', gap: 10,
          flexShrink: 0,
        }}>
          <div style={{
            width: 30, height: 30, borderRadius: 8, flexShrink: 0,
            background: T.violetG,
            border: `1px solid ${T.borderV}`,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            color: T.violet2,
          }}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
              <circle cx="12" cy="7" r="4" />
            </svg>
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ fontFamily: T.sans, fontSize: 14, fontWeight: 600, color: T.t1 }}>
              Perfis de usuário
            </div>
            <div style={{ fontFamily: T.mono, fontSize: 10, color: T.t4, letterSpacing: '0.04em' }}>
              Adapta o tema do device na hora e guia os widgets gerados pela IA
            </div>
          </div>
          <button
            onClick={onClose}
            style={{
              padding: '4px 8px', borderRadius: 6,
              background: 'transparent', border: 'none',
              color: T.t3, cursor: 'pointer', fontSize: 16,
            }}
          >
            ✕
          </button>
        </div>

        {/* Body — duas colunas */}
        <div style={{ flex: 1, display: 'flex', overflow: 'hidden', minHeight: 0 }}>
          {/* Coluna esquerda — lista */}
          <div style={{
            width: 240,
            borderRight: `1px solid ${T.border}`,
            display: 'flex', flexDirection: 'column',
            background: T.s2,
          }}>
            <div className="nexus-scroll" style={{ flex: 1, overflowY: 'auto', padding: 8 }}>
              {profiles.map(p => {
                const active = p.id === activeProfileId
                const selected = p.id === selectedId && !isNew
                return (
                  <button
                    key={p.id}
                    onClick={() => handleSelect(p.id)}
                    style={{
                      width: '100%',
                      display: 'flex', alignItems: 'center', gap: 10,
                      padding: '10px 12px',
                      marginBottom: 4,
                      borderRadius: 8,
                      background: selected ? T.violetG : 'transparent',
                      border: `1px solid ${selected ? T.borderV : 'transparent'}`,
                      color: selected ? T.violet2 : T.t2,
                      cursor: 'pointer',
                      textAlign: 'left',
                      transition: 'all 0.15s',
                    }}
                  >
                    <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', width: 24, height: 24, flexShrink: 0, color: selected ? T.violet2 : T.t3 }}>
                      {AGE_ICON[p.age_range]}
                    </span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{
                        fontFamily: T.sans, fontSize: 13, fontWeight: 500,
                        whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                      }}>
                        {p.name}
                      </div>
                      {active && (
                        <div style={{
                          fontFamily: T.mono, fontSize: 8, color: T.violet2,
                          letterSpacing: '0.12em', marginTop: 2,
                        }}>
                          ATIVO
                        </div>
                      )}
                    </div>
                  </button>
                )
              })}
            </div>
            <div style={{ padding: 8, borderTop: `1px solid ${T.border}` }}>
              <button
                onClick={handleNew}
                style={{
                  width: '100%',
                  padding: '9px 12px',
                  borderRadius: 8,
                  background: isNew ? T.violetG : T.s3,
                  border: `1px dashed ${isNew ? T.borderV : T.border}`,
                  color: isNew ? T.violet2 : T.t2,
                  cursor: 'pointer',
                  fontFamily: T.sans, fontSize: 12, fontWeight: 500,
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
                }}
              >
                <span style={{ fontSize: 14 }}>+</span> Novo perfil
              </button>
            </div>
          </div>

          {/* Coluna direita — formulário */}
          <div className="nexus-scroll" style={{ flex: 1, overflowY: 'auto', padding: 20 }}>
            {!showForm ? (
              <div style={{
                height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center',
                color: T.t3, fontFamily: T.sans, fontSize: 13,
              }}>
                Selecione um perfil ou crie um novo.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
                <DeviceThemePreview tokens={previewTokens} T={T} />

                <Field label="Nome" T={T}>
                  <input
                    value={draft.name}
                    onChange={e => handleField('name', e.target.value)}
                    placeholder="Ex: Maria, 75 anos"
                    style={inputStyle(T)}
                  />
                </Field>

                <RadioGroup
                  label="Faixa etária"
                  options={AGE_OPTIONS}
                  value={draft.age_range}
                  onChange={v => handleField('age_range', v)}
                  T={T}
                />

                <RadioGroup
                  label="Necessidades visuais"
                  options={VISUAL_OPTIONS}
                  value={draft.visual_needs}
                  onChange={v => handleField('visual_needs', v)}
                  T={T}
                />

                <RadioGroup
                  label="Familiaridade técnica"
                  options={TECH_OPTIONS}
                  value={draft.tech_familiarity}
                  onChange={v => handleField('tech_familiarity', v)}
                  T={T}
                />

                <RadioGroup
                  label="Estilo de interação"
                  options={STYLE_OPTIONS}
                  value={draft.interaction_style}
                  onChange={v => handleField('interaction_style', v)}
                  T={T}
                />

                <Field label="Contexto de uso" T={T}>
                  <input
                    value={draft.context}
                    onChange={e => handleField('context', e.target.value)}
                    placeholder="Ex: cozinha de casa, sala de aula, estúdio profissional"
                    style={inputStyle(T)}
                  />
                </Field>

                <Field label="Observações (precedência sobre as diretrizes)" T={T}>
                  <textarea
                    value={draft.notes}
                    onChange={e => handleField('notes', e.target.value)}
                    placeholder="Ex: prefere widgets grandes com cores vibrantes; precisa de botão para chamar a filha"
                    rows={4}
                    style={{ ...inputStyle(T), resize: 'vertical', fontFamily: T.sans }}
                  />
                </Field>

                {error && (
                  <div style={{
                    padding: '8px 12px',
                    background: 'rgba(248,113,113,0.1)',
                    border: `1px solid ${T.rose}`,
                    borderRadius: 8,
                    color: T.rose,
                    fontFamily: T.sans, fontSize: 12,
                  }}>
                    {error}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Footer */}
        {showForm && (
          <div style={{
            padding: '12px 20px',
            borderTop: `1px solid ${T.border}`,
            display: 'flex', alignItems: 'center', gap: 8,
            flexShrink: 0,
          }}>
            <button
              onClick={handleRemove}
              disabled={busy || isNew || isActive}
              style={{
                padding: '8px 14px', borderRadius: 8,
                background: 'transparent',
                border: `1px solid ${isActive || isNew ? T.border : 'rgba(248,113,113,0.3)'}`,
                color: isActive || isNew ? T.t4 : T.rose,
                cursor: busy || isNew || isActive ? 'not-allowed' : 'pointer',
                fontFamily: T.sans, fontSize: 12,
                opacity: busy || isNew || isActive ? 0.5 : 1,
              }}
              title={isActive ? 'Troque o perfil ativo antes de excluir' : ''}
            >
              Excluir
            </button>

            <div style={{ flex: 1 }} />

            <button
              onClick={onClose}
              style={{
                padding: '8px 14px', borderRadius: 8,
                background: 'transparent',
                border: `1px solid ${T.border}`,
                color: T.t2,
                cursor: 'pointer',
                fontFamily: T.sans, fontSize: 12,
              }}
            >
              Fechar
            </button>

            <button
              onClick={handleSetActive}
              disabled={busy || isNew || isActive || !selectedProfile}
              style={{
                padding: '8px 14px', borderRadius: 8,
                background: 'transparent',
                border: `1px solid ${T.borderV}`,
                color: T.violet2,
                cursor: busy || isNew || isActive || !selectedProfile ? 'not-allowed' : 'pointer',
                fontFamily: T.sans, fontSize: 12, fontWeight: 500,
                opacity: busy || isNew || isActive || !selectedProfile ? 0.4 : 1,
              }}
            >
              {isActive ? '✓ Ativo' : 'Tornar ativo'}
            </button>

            <button
              onClick={handleSave}
              disabled={busy || !draft.name.trim()}
              style={{
                padding: '8px 16px', borderRadius: 8,
                background: T.violetG,
                border: `1px solid ${T.borderV}`,
                color: T.violet2,
                cursor: busy || !draft.name.trim() ? 'not-allowed' : 'pointer',
                fontFamily: T.sans, fontSize: 12, fontWeight: 600,
                opacity: busy || !draft.name.trim() ? 0.5 : 1,
              }}
            >
              {busy ? 'Salvando...' : isNew ? 'Criar perfil' : 'Salvar'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Subcomponents
// ---------------------------------------------------------------------------

type ThemeT = ReturnType<typeof useTheme>['T']

function inputStyle(T: ThemeT): React.CSSProperties {
  return {
    width: '100%',
    padding: '8px 10px',
    background: T.s2,
    border: `1px solid ${T.border}`,
    borderRadius: 8,
    color: T.t1,
    fontFamily: T.sans,
    fontSize: 13,
    outline: 'none',
  }
}

function Field({ label, children, T }: { label: string; children: React.ReactNode; T: ThemeT }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <label style={{
        fontFamily: T.mono,
        fontSize: 9,
        color: T.t3,
        letterSpacing: '0.1em',
        textTransform: 'uppercase',
      }}>
        {label}
      </label>
      {children}
    </div>
  )
}

// ---------------------------------------------------------------------------
// DeviceThemePreview — mini-device com os tokens REAIS que este perfil aplica.
// Mostra o "antes de salvar": muda visual_needs/idade/estilo e o preview reage.
// Defaults espelham o tema base do device (apps/device/src/index.css).
// ---------------------------------------------------------------------------

const DEVICE_DEFAULTS: Record<string, string> = {
  '--bg': '#0c0c0e',
  '--surface-1': '#1a1a1d',
  '--surface-3': '#2d2d31',
  '--text-primary': '#ececef',
  '--text-tertiary': '#6b6b73',
  '--accent': '#0A84FF',
  '--timer-orange': '#F59E0B',
}

function DeviceThemePreview({ tokens, T }: { tokens: Record<string, string>; T: ThemeT }) {
  const tk = (name: string) => tokens[name] ?? DEVICE_DEFAULTS[name] ?? '#888'
  const scale = parseFloat(tokens['--ui-scale'] ?? '1')
  const s = (px: number) => px * scale
  const isAdapted = Object.keys(tokens).length > 0

  return (
    <Field label="Prévia no device (ao vivo)" T={T}>
      <div style={{
        borderRadius: 12,
        border: `1px solid ${T.border}`,
        background: tk('--bg'),
        padding: 12,
        display: 'flex', gap: 10, alignItems: 'stretch',
        transition: 'background 300ms ease',
      }}>
        {/* Mini timer — anel + tempo, como no device */}
        <div style={{
          flex: 1, borderRadius: 10, background: tk('--surface-1'),
          border: '1px solid rgba(255,255,255,0.07)',
          padding: '10px 12px', display: 'flex', flexDirection: 'column', gap: 6,
          transition: 'background 300ms ease',
        }}>
          <span style={{ fontFamily: T.sans, fontSize: s(9), color: tk('--text-tertiary'), fontWeight: 500 }}>
            Timer
          </span>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{
              width: s(34), height: s(34), borderRadius: '50%', flexShrink: 0,
              border: `2.5px solid ${tk('--timer-orange')}`,
              borderRightColor: tk('--surface-3'),
              transition: 'all 300ms ease',
            }} />
            <span style={{
              fontFamily: T.mono, fontSize: s(18), fontWeight: 600,
              color: tk('--text-primary'), letterSpacing: '-0.03em',
            }}>
              12:34
            </span>
          </div>
        </div>

        {/* Mini lembrete — texto + botão de acento */}
        <div style={{
          flex: 1, borderRadius: 10, background: tk('--surface-1'),
          border: '1px solid rgba(255,255,255,0.07)',
          padding: '10px 12px', display: 'flex', flexDirection: 'column', gap: 6,
          transition: 'background 300ms ease',
        }}>
          <span style={{ fontFamily: T.sans, fontSize: s(9), color: tk('--text-tertiary'), fontWeight: 500 }}>
            Lembrete
          </span>
          <span style={{ fontFamily: T.sans, fontSize: s(13), fontWeight: 600, color: tk('--text-primary') }}>
            Beber água
          </span>
          <div style={{
            alignSelf: 'flex-start',
            padding: `${s(3)}px ${s(10)}px`, borderRadius: 6,
            background: tk('--accent'), color: '#0c0c0e',
            fontFamily: T.sans, fontSize: s(9), fontWeight: 700,
            transition: 'background 300ms ease',
          }}>
            Feito
          </div>
        </div>
      </div>

      {/* Linha de tokens — o que o perfil muda de fato */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 6, flexWrap: 'wrap' }}>
        {isAdapted ? (
          <>
            {['--accent', '--bg', '--text-primary'].filter(n => tokens[n]).map(n => (
              <span key={n} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                <span style={{ width: 8, height: 8, borderRadius: 3, background: tokens[n], border: `1px solid ${T.border}` }} />
                <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4 }}>{n.slice(2)}</span>
              </span>
            ))}
            {tokens['--ui-scale'] && (
              <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t3, fontWeight: 600 }}>
                escala ×{tokens['--ui-scale']}
              </span>
            )}
          </>
        ) : (
          <span style={{ fontFamily: T.mono, fontSize: 9, color: T.t4 }}>
            perfil neutro — device fica no tema padrão
          </span>
        )}
      </div>
    </Field>
  )
}

function RadioGroup<T extends string>({
  label, options, value, onChange, T: theme,
}: {
  label: string
  options: RadioOption<T>[]
  value: T
  onChange: (v: T) => void
  T: ThemeT
}) {
  return (
    <Field label={label} T={theme}>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
        {options.map(opt => {
          const selected = opt.value === value
          return (
            <button
              key={opt.value}
              type="button"
              onClick={() => onChange(opt.value)}
              style={{
                padding: '7px 12px',
                borderRadius: 7,
                background: selected ? theme.violetG : theme.s2,
                border: `1px solid ${selected ? theme.borderV : theme.border}`,
                color: selected ? theme.violet2 : theme.t2,
                cursor: 'pointer',
                fontFamily: theme.sans,
                fontSize: 12,
                fontWeight: selected ? 600 : 400,
                transition: 'all 0.15s',
              }}
            >
              {opt.label}
            </button>
          )
        })}
      </div>
    </Field>
  )
}
