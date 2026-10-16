import { useEffect, useId, useMemo, useState } from 'react'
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
import { profileFirstName } from '../../utils/profileName'
import { ConfirmDialog } from '../shared/ConfirmDialog'
import { Dialog, DialogFooter, DialogHeader } from '../shared/Dialog'
import { Notice } from '../shared/Notice'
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

const AGE_LABEL: Record<AgeRange, string> = {
  child: 'criança',
  teen: 'adolescente',
  adult: 'adulto',
  elderly: 'idoso',
}

function profileInitial(name: string): string {
  return Array.from(name.trim())[0]?.toUpperCase() ?? '?'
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
    .replace(/[̀-ͯ]/g, '')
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
  const titleId = useId()
  const [selectedId, setSelectedId] = useState<string | null>(activeProfileId)
  const [draft, setDraft] = useState<UserProfile>(emptyProfile)
  // Texto exibido no campo de data (dd/mm/aaaa) — draft.birthdate guarda ISO.
  const [birthdateText, setBirthdateText] = useState('')
  // Primeira vez: sem perfis, abre direto no formulário de criação.
  const [isNew, setIsNew] = useState(() => profiles.length === 0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // "Personalizar mais" abre um painel à direita do formulário (o modal cresce).
  const [expanded, setExpanded] = useState(false)
  const [confirmingDelete, setConfirmingDelete] = useState(false)
  // Tokens de tema derivados do rascunho — mesma fonte do config_update real
  // (profile_theme.derive_theme_tokens via /api/user_profile/preview_theme).
  const [previewTokens, setPreviewTokens] = useState<Record<string, string>>({})
  // Cada resposta da prévia reanima o anel de pulso (o modal "sente" a mudança).
  const [previewTick, setPreviewTick] = useState(0)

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

  const requestRemove = () => {
    if (!selectedProfile) return
    if (selectedProfile.id === activeProfileId) {
      setError('Não é possível excluir o perfil ativo. Ative outro perfil primeiro.')
      return
    }
    setConfirmingDelete(true)
  }

  const handleRemove = async () => {
    if (!selectedProfile) return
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
      setConfirmingDelete(false)
    }
  }

  const isActive = !!selectedProfile && selectedProfile.id === activeProfileId
  const showForm = isNew || !!selectedProfile
  const draftAge = ageFromBirthdate(draft.birthdate)
  const canDelete = !isNew && !!selectedProfile && !isActive
  const canActivate = !isNew && !!selectedProfile && !isActive
  const showMore = showForm && expanded

  return (
    <>
      <Dialog
        labelledBy={titleId}
        locked={busy}
        className={`profile-modal${showMore ? ' profile-modal--expanded' : ''}`}
        onClose={onClose}
      >
        <DialogHeader
          titleId={titleId}
          title={isNew ? 'Novo perfil' : 'Seu perfil'}
          onClose={onClose}
          closeLabel="Fechar perfis"
          closeDisabled={busy}
        />

        <div className="profile-modal__layout">
          <div className="profile-modal__main nx-dialog__body nexus-scroll">
            {/* Só aparece quando há mais de uma pessoa para alternar */}
            {(profiles.length > 0) && (
              <div className="profile-people" role="group" aria-label="Perfis">
                {profiles.map(p => {
                  const selected = p.id === selectedId && !isNew
                  return (
                    <button
                      key={p.id}
                      type="button"
                      className="profile-person"
                      aria-pressed={selected}
                      onClick={() => handleSelect(p.id)}
                    >
                      <span className="profile-person__avatar" aria-hidden="true">{profileInitial(profileFirstName(p))}</span>
                      {profileFirstName(p)}
                      {p.id === activeProfileId && <span className="profile-person__use">em uso</span>}
                    </button>
                  )
                })}
                <button
                  type="button"
                  className="profile-person profile-person--new"
                  aria-pressed={isNew}
                  onClick={handleNew}
                >
                  <span className="profile-person__avatar" aria-hidden="true">+</span>
                  Novo
                </button>
              </div>
            )}

            {showForm && (
              <div className="profile-form">
                <div className="profile-field">
                  <label className="profile-field__label" htmlFor="profile-first-name">Como podemos te chamar?</label>
                  <input
                    id="profile-first-name"
                    className="profile-input"
                    name="first_name"
                    autoComplete="given-name"
                    data-autofocus={isNew || undefined}
                    spellCheck={false}
                    value={draft.first_name}
                    onChange={e => handleIdentity('first_name', e.target.value)}
                    placeholder="Seu primeiro nome"
                  />
                </div>

                <SegmentedField
                  label="Tamanho do texto e contraste"
                  options={VISUAL_OPTIONS}
                  value={draft.visual_needs}
                  onChange={v => handleField('visual_needs', v)}
                />

                <button
                  type="button"
                  className="profile-more-toggle"
                  aria-expanded={expanded}
                  aria-controls="profile-more"
                  onClick={() => setExpanded(current => !current)}
                >
                  Personalizar mais
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M9 6l6 6-6 6" />
                  </svg>
                </button>

                {error && <Notice kind="error">{error}</Notice>}
              </div>
            )}
          </div>

          {showForm && (
            // inert enquanto fechado: o conteúdo continua montado (a prévia não perde o estado),
            // mas some do foco e dos leitores de tela.
            <aside
              id="profile-more"
              className="profile-modal__more nexus-scroll"
              aria-label="Personalizar mais"
              inert={!expanded}
            >
              <div className="profile-modal__more-inner">
                <ProfilePreview tokens={previewTokens} pulseKey={previewTick} />

                <div className="profile-field">
                  <label className="profile-field__label" htmlFor="profile-last-name">Sobrenome <span>(opcional)</span></label>
                  <input
                    id="profile-last-name"
                    className="profile-input"
                    name="last_name"
                    autoComplete="family-name"
                    spellCheck={false}
                    value={draft.last_name}
                    onChange={e => handleIdentity('last_name', e.target.value)}
                  />
                </div>

                <div className="profile-field">
                  <label className="profile-field__label" htmlFor="profile-birthdate">Aniversário <span>(opcional)</span></label>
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
                    <span className="profile-field__hint">{draftAge} anos · {AGE_LABEL[draft.age_range]}</span>
                  )}
                </div>

                <SegmentedField
                  label="Experiência com tecnologia"
                  options={TECH_OPTIONS}
                  value={draft.tech_familiarity}
                  onChange={v => handleField('tech_familiarity', v)}
                />
                <SegmentedField
                  label="Quanto mostrar de uma vez"
                  options={STYLE_OPTIONS}
                  value={draft.interaction_style}
                  onChange={v => handleField('interaction_style', v)}
                />

                <div className="profile-field">
                  <label className="profile-field__label" htmlFor="profile-context">Onde você usa o painel? <span>(opcional)</span></label>
                  <input
                    id="profile-context"
                    className="profile-input"
                    value={draft.context}
                    onChange={e => handleField('context', e.target.value)}
                    placeholder="Cozinha, sala de aula, estúdio…"
                  />
                </div>

                <div className="profile-field">
                  <label className="profile-field__label" htmlFor="profile-notes">Algo mais que devemos saber? <span>(opcional)</span></label>
                  <textarea
                    id="profile-notes"
                    className="profile-input profile-textarea"
                    value={draft.notes}
                    onChange={e => handleField('notes', e.target.value)}
                    placeholder="Prefere widgets grandes e cores vivas, por exemplo."
                    rows={3}
                  />
                </div>
              </div>
            </aside>
          )}
        </div>

        {showForm && (
          <DialogFooter className="profile-footer">
            {canDelete && (
              <button type="button" className="profile-delete" onClick={requestRemove} disabled={busy}>
                Excluir perfil
              </button>
            )}
            <span className="profile-footer__gap" />
            {canActivate && (
              <button type="button" className="nx-btn nx-btn--soft" onClick={handleSetActive} disabled={busy}>
                Usar este perfil
              </button>
            )}
            <button
              type="button"
              className="nx-btn nx-btn--primary"
              onClick={handleSave}
              disabled={busy || !draft.first_name.trim()}
            >
              {busy ? 'Salvando…' : isNew ? 'Criar perfil' : 'Salvar'}
            </button>
          </DialogFooter>
        )}
      </Dialog>

      {confirmingDelete && selectedProfile && (
        <ConfirmDialog
          tone="danger"
          title={`Excluir o perfil "${selectedProfile.name}"?`}
          description="O perfil e as preferências dele serão removidos. Isso não pode ser desfeito."
          confirmLabel="Excluir perfil"
          busy={busy}
          onConfirm={() => void handleRemove()}
          onCancel={() => setConfirmingDelete(false)}
        />
      )}
    </>
  )
}

// ---------------------------------------------------------------------------
// Subcomponents
// ---------------------------------------------------------------------------

function SegmentedField<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: RadioOption<T>[]
  value: T
  onChange: (v: T) => void
}) {
  const labelId = useId()
  return (
    <div className="profile-field">
      <span className="profile-field__label" id={labelId}>{label}</span>
      <div className="profile-seg" role="radiogroup" aria-labelledby={labelId}>
        {options.map(opt => (
          <button
            key={opt.value}
            type="button"
            role="radio"
            aria-checked={opt.value === value}
            className="profile-seg__option"
            onClick={() => onChange(opt.value)}
          >
            {opt.label}
          </button>
        ))}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// ProfilePreview — mini-device com os tokens REAIS que este perfil aplica
// (mesma fonte do config_update: /api/user_profile/preview_theme).
// ---------------------------------------------------------------------------

const DEVICE_DEFAULTS: Record<string, string> = {
  '--bg': '#0c0c0e',
  '--surface-1': '#1a1a1d',
  '--surface-3': '#2d2d31',
  '--text-primary': '#ececef',
  '--text-tertiary': '#6b6b73',
  '--accent': '#51AAE5',
  '--timer-orange': '#F59E0B',
}

function ProfilePreview({ tokens, pulseKey }: { tokens: Record<string, string>; pulseKey: number }) {
  const tk = (token: string) => tokens[token] ?? DEVICE_DEFAULTS[token] ?? '#888'
  const scale = parseFloat(tokens['--ui-scale'] ?? '1')
  const s = (px: number) => px * scale

  return (
    <div className="profile-preview" aria-label="Prévia no dispositivo" role="img">
      <div className="profile-preview__screen" style={{ background: tk('--bg') }}>
        <div className="profile-preview__card" style={{ background: tk('--surface-1') }}>
          <span style={{ fontSize: s(9), color: tk('--text-tertiary') }}>Timer</span>
          <div className="profile-preview__timer-row">
            <div
              className="profile-preview__ring"
              style={{
                width: s(30),
                height: s(30),
                border: `2.5px solid ${tk('--timer-orange')}`,
                borderRightColor: tk('--surface-3'),
              }}
            />
            <span style={{ fontSize: s(17), fontWeight: 600, color: tk('--text-primary') }}>12:34</span>
          </div>
        </div>
        <div className="profile-preview__card" style={{ background: tk('--surface-1') }}>
          <span style={{ fontSize: s(9), color: tk('--text-tertiary') }}>Lembrete</span>
          <span style={{ fontSize: s(13), fontWeight: 600, color: tk('--text-primary') }}>Beber água</span>
          <span
            className="profile-preview__cta"
            style={{ padding: `${s(3)}px ${s(10)}px`, background: tk('--accent'), color: '#0c0c0e', fontSize: s(9) }}
          >
            Feito
          </span>
        </div>
      </div>
      <div key={pulseKey} className="profile-preview__pulse" aria-hidden="true" />
    </div>
  )
}
