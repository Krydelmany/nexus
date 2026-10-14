import { useEffect, useMemo, useRef, useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { SERVER_URL } from '../../config'
import type {
  AgeRange,
  InteractionStyle,
  TechFamiliarity,
  UserProfile,
  VisualNeeds,
} from '../../types/desktop'
import {
  ageFromBirthdate,
  ageRangeFromBirthdate,
  formatBirthdateInput,
  maskBirthdateInput,
  parseBirthdateInput,
} from '../../utils/profileAge'
import './user-profile-modal.css'

interface UserProfileModalProps {
  open: boolean
  onClose: () => void
  profiles: UserProfile[]
  activeProfileId: string | null
  onSetActive: (id: string) => Promise<void>
  onUpsert: (profile: UserProfile) => Promise<void>
  onRemove: (id: string) => Promise<void>
}

type RadioOption<T extends string> = { value: T; label: string; hint?: string }

const VISUAL_OPTIONS: RadioOption<VisualNeeds>[] = [
  { value: 'standard', label: 'Padrão' },
  { value: 'low_vision', label: 'Letras maiores' },
  { value: 'high_contrast', label: 'Alto contraste' },
]

const TECH_OPTIONS: RadioOption<TechFamiliarity>[] = [
  { value: 'low', label: 'Pouca experiência' },
  { value: 'medium', label: 'Intermediária' },
  { value: 'high', label: 'Muita experiência' },
]

const STYLE_OPTIONS: RadioOption<InteractionStyle>[] = [
  { value: 'playful', label: 'Mais visual' },
  { value: 'balanced', label: 'Equilibrado' },
  { value: 'minimal', label: 'Mais simples' },
]

// Rótulo curto do perfil na lista — dá contexto sem abrir o formulário.
const AGE_TAG: Record<AgeRange, string> = {
  child: 'CRIANÇA',
  teen: 'ADOLESCENTE',
  adult: 'ADULTO',
  elderly: 'IDOSO',
}

const VISUAL_TAG: Record<VisualNeeds, string> = {
  standard: 'PADRÃO',
  low_vision: 'LETRAS MAIORES',
  high_contrast: 'ALTO CONTRASTE',
}

function profileTag(profile: UserProfile): string {
  return `${AGE_TAG[profile.age_range]} · ${VISUAL_TAG[profile.visual_needs]}`
}

function profileInitial(name: string): string {
  return Array.from(name.trim())[0]?.toUpperCase() ?? '?'
}

function ProfileIcon({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <circle cx="12" cy="9" r="3" />
      <path d="M6.5 19c.8-2.5 2.8-4 5.5-4s4.7 1.5 5.5 4" />
    </svg>
  )
}

function emptyProfile(): UserProfile {
  return {
    id: '',
    first_name: '',
    last_name: '',
    birthdate: '',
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
  // Texto exibido no campo de data (dd/mm/aaaa) — draft.birthdate guarda ISO.
  const [birthdateText, setBirthdateText] = useState('')
  const [isNew, setIsNew] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Tokens de tema derivados do rascunho — mesma fonte do config_update real
  // (profile_theme.derive_theme_tokens via /api/user_profile/preview_theme).
  const [previewTokens, setPreviewTokens] = useState<Record<string, string>>({})
  // Cada resposta da prévia reanima o anel de pulso (o modal "sente" a mudança).
  const [previewTick, setPreviewTick] = useState(0)
  const listRef = useRef<HTMLDivElement | null>(null)

  // ESC fecha — atalho esperado em qualquer modal, e não existia aqui.
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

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
      .then(d => {
        if (cancelled) return
        setPreviewTokens(d.tokens ?? {})
        setPreviewTick(t => t + 1)
      })
      .catch(() => { if (!cancelled) setPreviewTokens({}) })
    return () => { cancelled = true }
  }, [open, draft.age_range, draft.visual_needs, draft.tech_familiarity, draft.interaction_style])

  const selectedProfile = useMemo(
    () => profiles.find(p => p.id === selectedId) ?? null,
    [profiles, selectedId],
  )

  const activeProfile = useMemo(
    () => profiles.find(p => p.id === activeProfileId) ?? null,
    [profiles, activeProfileId],
  )

  // Baseline do rascunho: mostra "alterações não salvas" sem mentir no caso de
  // perfil novo (baseline = formulário vazio).
  const baseline = useMemo(
    () => (isNew ? emptyProfile() : selectedProfile ?? emptyProfile()),
    [isNew, selectedProfile],
  )
  const isDirty = useMemo(
    () => JSON.stringify(draft) !== JSON.stringify(baseline),
    [draft, baseline],
  )

  useEffect(() => {
    if (!open) return
    if (activeProfileId && !selectedId) setSelectedId(activeProfileId)
  }, [open, activeProfileId, selectedId])

  useEffect(() => {
    if (isNew) return
    if (selectedProfile) {
      setDraft(selectedProfile)
      setBirthdateText(formatBirthdateInput(selectedProfile.birthdate))
    } else {
      setDraft(emptyProfile())
      setBirthdateText('')
    }
  }, [selectedProfile, isNew])

  useEffect(() => {
    if (!isNew) return
    const list = listRef.current
    if (list) list.scrollTop = list.scrollHeight
  }, [isNew])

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
    setBirthdateText('')
  }

  const handleField = <K extends keyof UserProfile>(key: K, value: UserProfile[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }))
  }

  // Nome completo é derivado de first/last (mesma regra do backend).
  const handleIdentity = (key: 'first_name' | 'last_name', value: string) => {
    setDraft(prev => {
      const next = { ...prev, [key]: value }
      next.name = [next.first_name, next.last_name]
        .map(part => part.trim())
        .filter(Boolean)
        .join(' ')
      return next
    })
  }

  // Data de nascimento: a máscara garante dd/mm/aaaa na tela; o rascunho guarda
  // ISO, e a faixa etária é derivada da data (mesma regra do backend).
  const handleBirthdate = (text: string) => {
    const masked = maskBirthdateInput(text)
    setBirthdateText(masked)
    const iso = parseBirthdateInput(masked)
    setDraft(prev => {
      const next = { ...prev, birthdate: iso ?? '' }
      const derived = iso ? ageRangeFromBirthdate(iso) : null
      if (derived) next.age_range = derived
      return next
    })
  }

  const handleSave = async () => {
    setError(null)
    if (!draft.first_name.trim()) {
      setError('Dê um nome ao perfil para salvar.')
      return
    }
    setBusy(true)
    try {
      const profile: UserProfile = {
        ...draft,
        first_name: draft.first_name.trim(),
        last_name: draft.last_name.trim(),
        name: [draft.first_name, draft.last_name]
          .map(part => part.trim())
          .filter(Boolean)
          .join(' '),
      }
      const id = draft.id || slugify(profile.name)
      await onUpsert({ ...profile, id })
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
      setError('Não é possível excluir o perfil ativo. Ative outro perfil primeiro.')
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
  const isDark = themeKey.startsWith('dark')
  const draftAge = ageFromBirthdate(draft.birthdate)

  // Cores do tema ativo entram como custom properties escopadas ao modal — o
  // CSS cuida de hover/foco/movimento, o TS só entrega os valores.
  const themeVars = {
    '--pm-bg': isDark ? 'rgba(22, 22, 27, 0.94)' : 'rgba(255, 255, 255, 0.97)',
    '--pm-rail': isDark ? 'rgba(13, 13, 17, 0.74)' : 'rgba(243, 243, 248, 0.92)',
    '--pm-card': isDark ? 'rgba(37, 37, 45, 0.68)' : 'rgba(248, 248, 251, 0.95)',
    '--pm-card-strong': isDark ? 'rgba(45, 45, 55, 0.88)' : '#ffffff',
    '--pm-hover': isDark ? 'rgba(255, 255, 255, 0.055)' : 'rgba(0, 0, 0, 0.04)',
    '--pm-line': isDark ? 'rgba(255, 255, 255, 0.09)' : 'rgba(0, 0, 0, 0.08)',
    '--pm-line-strong': isDark ? 'rgba(255, 255, 255, 0.16)' : 'rgba(0, 0, 0, 0.14)',
    '--pm-topline': isDark ? 'rgba(255, 255, 255, 0.16)' : 'rgba(255, 255, 255, 0.9)',
    '--pm-t1': T.t1,
    '--pm-t2': T.t2,
    '--pm-t3': T.t3,
    '--pm-accent': T.violet,
    '--pm-accent-text': T.violet2,
    '--pm-accent-soft': T.violetG,
    '--pm-accent-line': T.borderV,
    '--pm-on-accent': T.violetT,
    '--pm-green': T.green,
    '--pm-danger': T.rose,
    '--pm-danger-soft': isDark ? 'rgba(255, 69, 58, 0.12)' : 'rgba(180, 35, 24, 0.08)',
    '--pm-amber': T.amber,
    '--pm-shadow': isDark
      ? '0 32px 80px rgba(0, 0, 0, 0.62), 0 0 0 1px rgba(255, 255, 255, 0.04), inset 0 1px 0 rgba(255, 255, 255, 0.05)'
      : '0 32px 72px rgba(15, 23, 42, 0.18), 0 0 0 1px rgba(255, 255, 255, 0.6)',
    '--pm-sans': T.sans,
    '--pm-mono': T.mono,
  } as Record<string, string>

  return (
    <div className="profile-modal-backdrop" onClick={onClose}>
      <div
        className="profile-modal"
        style={themeVars as React.CSSProperties}
        onClick={e => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="profile-modal-title"
      >
        {/* Header — quem é o painel agora + fechar */}
        <header className="profile-modal__header">
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="profile-modal__eyebrow">Configuração do device</div>
            <div id="profile-modal-title" className="profile-modal__title">Perfis de usuário</div>
            <div className="profile-modal__subtitle">
              Quem usa o painel, e como ele se adapta a essa pessoa.
            </div>
          </div>
          {activeProfile && (
            <span className="profile-modal__active-pill" title={`Ativo agora: ${activeProfile.name}`}>
              <span>Ativo:</span>
              <strong>{activeProfile.name}</strong>
            </span>
          )}
          <button className="profile-modal__close" onClick={onClose} aria-label="Fechar perfis">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </header>

        <div className="profile-modal__body">
          {/* Trilho de pessoas */}
          <aside className="profile-modal__rail">
            <div className="profile-modal__rail-head">
              <span>Pessoas</span>
              <span>{profiles.length}</span>
            </div>
            <div
              ref={listRef}
              className="profile-modal__list nexus-scroll"
              role="listbox"
              aria-label="Perfis de usuário"
            >
              {profiles.map(p => {
                const active = p.id === activeProfileId
                const selected = p.id === selectedId && !isNew
                return (
                  <button
                    key={p.id}
                    type="button"
                    role="option"
                    aria-selected={selected}
                    className="profile-row"
                    data-selected={selected}
                    onClick={() => handleSelect(p.id)}
                  >
                    <span className="profile-row__bar" aria-hidden="true" />
                    <span className="profile-row__avatar" aria-hidden="true">
                      {profileInitial(p.name)}
                    </span>
                    <span className="profile-row__body">
                      <span className="profile-row__name">{p.name}</span>
                      <span className="profile-row__meta">
                        {active && (
                          <span className="profile-row__badge">ATIVO</span>
                        )}
                        <span className="profile-row__tag">{profileTag(p)}</span>
                      </span>
                    </span>
                  </button>
                )
              })}
              {isNew && <DraftProfileRow name={draft.name} />}
              {profiles.length === 0 && !isNew && (
                <div className="profile-modal__rail-empty">
                  Nenhum perfil ainda.
                  <br />
                  Crie o primeiro para o painel se adaptar a alguém.
                </div>
              )}
            </div>
            <div className="profile-modal__rail-foot">
              <button
                type="button"
                className="profile-new"
                data-active={isNew}
                aria-pressed={isNew}
                onClick={handleNew}
              >
                <span className="profile-new__plus" aria-hidden="true">+</span>
                Novo perfil
              </button>
            </div>
          </aside>

          {/* Formulário */}
          <section className="profile-modal__content nexus-scroll">
            {!showForm ? (
              <div className="profile-empty">
                <ProfileIcon size={26} />
                <span>Selecione um perfil à esquerda ou crie um novo.</span>
              </div>
            ) : (
              <div className="profile-form">
                <ProfilePreview tokens={previewTokens} name={draft.name} pulseKey={previewTick} />

                <div className="profile-grid">
                  <div className="profile-field">
                    <label className="profile-field__label" htmlFor="profile-first-name">Primeiro nome</label>
                    <input
                      id="profile-first-name"
                      className="profile-input"
                      name="first_name"
                      autoComplete="given-name"
                      spellCheck={false}
                      value={draft.first_name}
                      onChange={e => handleIdentity('first_name', e.target.value)}
                      placeholder="Ex: Maria"
                    />
                  </div>
                  <div className="profile-field">
                    <label className="profile-field__label" htmlFor="profile-last-name">Sobrenome</label>
                    <input
                      id="profile-last-name"
                      className="profile-input"
                      name="last_name"
                      autoComplete="family-name"
                      spellCheck={false}
                      value={draft.last_name}
                      onChange={e => handleIdentity('last_name', e.target.value)}
                      placeholder="Ex: Souza"
                    />
                  </div>
                </div>

                <div className="profile-grid">
                  <div className="profile-field">
                    <label className="profile-field__label" htmlFor="profile-birthdate">Data de aniversário</label>
                    <span className="profile-field__hint">A faixa etária é calculada a partir da data.</span>
                    <div className="profile-birthdate">
                      <input
                        id="profile-birthdate"
                        className="profile-input"
                        inputMode="numeric"
                        autoComplete="bday"
                        maxLength={10}
                        value={birthdateText}
                        onChange={e => handleBirthdate(e.target.value)}
                        placeholder="dd/mm/aaaa"
                      />
                      {draftAge !== null && (
                        <span className="profile-age-result">
                          {draftAge} anos · {AGE_TAG[draft.age_range]}
                        </span>
                      )}
                    </div>
                  </div>
                  <ChoiceGroup
                    label="Preferências visuais"
                    hint="Muda tamanho de texto e contraste no painel."
                    options={VISUAL_OPTIONS}
                    value={draft.visual_needs}
                    onChange={v => handleField('visual_needs', v)}
                  />
                  <ChoiceGroup
                    label="Experiência com tecnologia"
                    hint="Quanta instrução o painel deve dar."
                    options={TECH_OPTIONS}
                    value={draft.tech_familiarity}
                    onChange={v => handleField('tech_familiarity', v)}
                  />
                  <ChoiceGroup
                    label="Estilo de interação"
                    hint="Quanto o painel mostra de uma vez."
                    options={STYLE_OPTIONS}
                    value={draft.interaction_style}
                    onChange={v => handleField('interaction_style', v)}
                  />
                </div>

                <div className="profile-field">
                  <label className="profile-field__label" htmlFor="profile-context">Contexto de uso</label>
                  <input
                    id="profile-context"
                    className="profile-input"
                    value={draft.context}
                    onChange={e => handleField('context', e.target.value)}
                    placeholder="Ex: cozinha de casa, sala de aula, estúdio profissional"
                  />
                </div>

                <div className="profile-field">
                  <label className="profile-field__label" htmlFor="profile-notes">Observações</label>
                  <span className="profile-field__hint">Tem precedência sobre as diretrizes automáticas do perfil.</span>
                  <textarea
                    id="profile-notes"
                    className="profile-textarea"
                    value={draft.notes}
                    onChange={e => handleField('notes', e.target.value)}
                    placeholder="Ex: prefere widgets grandes com cores vibrantes; precisa de um botão para chamar a filha"
                    rows={4}
                    style={{ resize: 'vertical' }}
                  />
                </div>

                {error && (
                  <div className="profile-error" role="alert">
                    <span aria-hidden="true">⚠</span>
                    <span>{error}</span>
                  </div>
                )}
              </div>
            )}
          </section>
        </div>

        {/* Footer — estado do rascunho + hierarquia clara de ações */}
        {showForm && (
          <footer className="profile-footer">
            <button
              type="button"
              className="profile-btn profile-btn--danger"
              onClick={handleRemove}
              disabled={busy || isNew || isActive}
              title={isActive ? 'Troque o perfil ativo antes de excluir' : ''}
            >
              Excluir
            </button>

            <span className="profile-footer__gap" />

            {isDirty && (
              <span className="profile-footer__status">
                <span className="profile-footer__status-dot" aria-hidden="true" />
                {isNew ? 'Perfil não criado' : 'Alterações não salvas'}
              </span>
            )}

            <button type="button" className="profile-btn" onClick={onClose}>
              Fechar
            </button>

            <button
              type="button"
              className="profile-btn profile-btn--accent"
              onClick={handleSetActive}
              disabled={busy || isNew || isActive || !selectedProfile}
            >
              {isActive ? '✓ Ativo' : 'Tornar ativo'}
            </button>

            <button
              type="button"
              className="profile-btn profile-btn--primary"
              onClick={handleSave}
              disabled={busy || !draft.first_name.trim()}
            >
              {busy ? 'Salvando…' : isNew ? 'Criar perfil' : 'Salvar'}
            </button>
          </footer>
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Subcomponents
// ---------------------------------------------------------------------------

// Linha provisória do trilho: mesmo tratamento do botão "Novo perfil" (borda
// tracejada, sem fundo), com o nome do rascunho ao vivo. Metadados só ao salvar.
function DraftProfileRow({ name }: { name: string }) {
  const label = name.trim()
  return (
    <div
      role="option"
      aria-selected="true"
      aria-label={label ? `Novo perfil: ${label}` : 'Novo perfil'}
      className="profile-row profile-row--draft"
    >
      <span className="profile-row__avatar" aria-hidden="true">
        {label ? profileInitial(label) : '+'}
      </span>
      <span className="profile-row__body">
        <span className={label ? 'profile-row__name' : 'profile-row__name profile-row__name--placeholder'}>
          {label || 'Novo perfil'}
        </span>
      </span>
    </div>
  )
}

function ChoiceGroup<T extends string>({
  label,
  hint,
  options,
  value,
  onChange,
}: {
  label: string
  hint?: string
  options: RadioOption<T>[]
  value: T
  onChange: (v: T) => void
}) {
  return (
    <div className="profile-field">
      <span className="profile-field__label">{label}</span>
      {hint && <span className="profile-field__hint">{hint}</span>}
      <div className="profile-chips" role="radiogroup" aria-label={label}>
        {options.map(opt => {
          const selected = opt.value === value
          return (
            <button
              key={opt.value}
              type="button"
              role="radio"
              aria-checked={selected}
              className="profile-chip"
              data-selected={selected}
              onClick={() => onChange(opt.value)}
            >
              <span className="profile-chip__dot" aria-hidden="true" />
              {opt.label}
            </button>
          )
        })}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// ProfilePreview — mini-device com os tokens REAIS que este perfil aplica.
// Este é o hero do modal: mostra "antes de salvar" o que a escolha faz com o
// painel, incluindo a régua de status (mesma anatomia da régua real do device).
// ---------------------------------------------------------------------------

const DEVICE_DEFAULTS: Record<string, string> = {
  '--bg': '#0c0c0e',
  '--surface-1': '#1a1a1d',
  '--surface-3': '#2d2d31',
  '--text-primary': '#ececef',
  '--text-tertiary': '#6b6b73',
  '--text-disabled': '#4a4a52',
  '--accent': '#0A84FF',
  '--timer-orange': '#F59E0B',
}

function ProfilePreview({
  tokens,
  name,
  pulseKey,
}: {
  tokens: Record<string, string>
  name: string
  pulseKey: number
}) {
  const tk = (token: string) => tokens[token] ?? DEVICE_DEFAULTS[token] ?? '#888'
  const scale = parseFloat(tokens['--ui-scale'] ?? '1')
  const s = (px: number) => px * scale
  const isAdapted = Object.keys(tokens).length > 0
  const profileLabel = name.trim() ? name.trim().toUpperCase() : 'SEM PERFIL'

  return (
    <div className="profile-preview">
      <div className="profile-preview__head">
        <span className="profile-preview__label">Prévia no device</span>
        <span className="profile-preview__live">
          <span className="profile-preview__live-dot" aria-hidden="true" />
          ao vivo
        </span>
      </div>

      <div className="profile-preview__screen" style={{ background: tk('--bg') }}>
        <div className="profile-preview__stage">
          {/* Mini timer — anel + tempo, como no device */}
          <div className="profile-preview__card" style={{ background: tk('--surface-1') }}>
            <span className="profile-preview__card-label" style={{ fontSize: s(9), color: tk('--text-tertiary') }}>
              Timer
            </span>
            <div className="profile-preview__timer-row">
              <div
                className="profile-preview__ring"
                style={{
                  width: s(34),
                  height: s(34),
                  border: `2.5px solid ${tk('--timer-orange')}`,
                  borderRightColor: tk('--surface-3'),
                }}
              />
              <span className="profile-preview__time" style={{ fontSize: s(18), color: tk('--text-primary') }}>
                12:34
              </span>
            </div>
          </div>

          {/* Mini lembrete — texto + botão de acento */}
          <div className="profile-preview__card" style={{ background: tk('--surface-1') }}>
            <span className="profile-preview__card-label" style={{ fontSize: s(9), color: tk('--text-tertiary') }}>
              Lembrete
            </span>
            <span className="profile-preview__reminder-title" style={{ fontSize: s(13), color: tk('--text-primary') }}>
              Beber água
            </span>
            <span
              className="profile-preview__cta"
              style={{ padding: `${s(3)}px ${s(10)}px`, background: tk('--accent'), color: '#0c0c0e', fontSize: s(9) }}
            >
              Feito
            </span>
          </div>
        </div>

        {/* Régua de status — espelha a régua real do painel */}
        <div
          className="profile-preview__status"
          style={{ background: tk('--surface-1'), fontSize: s(8.5), color: tk('--text-tertiary') }}
        >
          <span className="profile-preview__status-dot" style={{ background: tk('--accent') }} aria-hidden="true" />
          <span>conectado</span>
          <span className="profile-preview__status-sep" aria-hidden="true" />
          <span style={{ color: tk('--text-primary') }}>PERFIL {profileLabel}</span>
          <span className="profile-preview__status-gap" />
          <span>12:34</span>
        </div>
      </div>

      {/* Linha de tokens — o que o perfil muda de fato */}
      <div className="profile-preview__tokens">
        {isAdapted ? (
          <>
            {['--accent', '--bg', '--text-primary'].filter(n => tokens[n]).map(n => (
              <span key={n} className="profile-preview__token">
                <span className="profile-preview__swatch" style={{ background: tokens[n] }} />
                {n.slice(2)}
              </span>
            ))}
            {tokens['--ui-scale'] && (
              <span className="profile-preview__scale">escala ×{tokens['--ui-scale']}</span>
            )}
          </>
        ) : (
          <span className="profile-preview__neutral">
            perfil neutro — o painel fica no tema padrão
          </span>
        )}
      </div>

      {/* Reanima a cada mudança de token: o modal "sente" a prévia atualizar */}
      <div key={pulseKey} className="profile-preview__pulse" aria-hidden="true" />
    </div>
  )
}
