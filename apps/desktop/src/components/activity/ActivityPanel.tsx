import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { useActivityFeed } from '../../hooks/useActivityFeed'
import { ConfirmButton } from '../shared/ConfirmButton'
import { Notice } from '../shared/Notice'
import { Skeleton, SkeletonRegion } from '../shared/Skeleton'
import { CLEAR_CONFIRM_WINDOW_MS, confirmationStep } from '../widget-studio/widgetStudioState'
import type { ActivityEvent } from './activityApi'
import {
  ACTIVITY_FILTERS,
  ACTOR_LABELS,
  countByFilter,
  eventChips,
  formatClock,
  groupByDay,
  isProblem,
  matchesFilter,
  matchesQuery,
  type ActivityFilter,
} from './activityModel'
import '../shared/page.css'
import './activity.css'

const ICONS: Record<ActivityEvent['category'], ReactNode> = {
  panel: <><rect x="4" y="4" width="7" height="7" rx="1.5" /><rect x="13" y="4" width="7" height="7" rx="1.5" /><rect x="4" y="13" width="7" height="7" rx="1.5" /><path d="M16.5 13v7M13 16.5h7" /></>,
  assistant: <path d="M12 3c.7 5.2 3.9 8.4 9 9-5.1.6-8.3 3.8-9 9-.7-5.2-3.9-8.4-9-9 5.1-.6 8.3-3.8 9-9Z" />,
  device: <><rect x="3" y="5" width="18" height="12" rx="2" /><path d="M8 21h8M12 17v4" /></>,
  system: <><circle cx="12" cy="12" r="3" /><path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M18.4 5.6l-1.8 1.8M7.4 16.6l-1.8 1.8" /></>,
}

const PROBLEM_ICON = <><path d="M12 4l9 16H3L12 4Z" /><path d="M12 10v4M12 17h.01" /></>

function EventIcon({ event }: { event: ActivityEvent }) {
  return (
    <span className="activity-item__icon" aria-hidden="true">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        {isProblem(event) ? PROBLEM_ICON : ICONS[event.category]}
      </svg>
    </span>
  )
}

function ActivityItem({ event }: { event: ActivityEvent }) {
  const chips = eventChips(event)
  const when = new Date(event.ts)
  return (
    <li className="activity-item" data-severity={event.severity} data-category={event.category}>
      <EventIcon event={event} />
      <div className="activity-item__body">
        <div className="activity-item__head">
          <strong>{event.title}</strong>
          <time dateTime={event.ts} title={Number.isNaN(when.getTime()) ? undefined : when.toLocaleString('pt-BR')}>
            {formatClock(event.ts)}
          </time>
        </div>
        {event.detail && <p className="activity-item__detail">{event.detail}</p>}
        <div className="activity-item__meta">
          <span className="activity-chip" data-actor={event.actor}>{ACTOR_LABELS[event.actor]}</span>
          {chips.map(chip => <span key={chip} className="activity-chip activity-chip--quiet">{chip}</span>)}
        </div>
      </div>
    </li>
  )
}

function ActivitySkeleton() {
  return (
    <SkeletonRegion label="Carregando atividade">
      <div className="activity-days">
        {[0, 1].map(group => (
          <section key={group} className="activity-day">
            <Skeleton width={72} height={11} className="activity-day__skeleton-label" />
            <ul className="activity-list">
              {Array.from({ length: group === 0 ? 3 : 2 }, (_, index) => (
                <li key={index} className="activity-item">
                  <Skeleton width={32} height={32} radius="50%" />
                  <div className="activity-item__body">
                    <Skeleton width={`${46 + ((index * 17) % 30)}%`} height={13} />
                    <Skeleton width="72%" height={11} style={{ marginTop: 8 }} />
                    <Skeleton width={64} height={18} radius={9} style={{ marginTop: 10 }} />
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </SkeletonRegion>
  )
}

export function ActivityPanel({ connected }: { connected: boolean }) {
  const feed = useActivityFeed(connected)
  const [filter, setFilter] = useState<ActivityFilter>('all')
  const [query, setQuery] = useState('')
  const [clearArmed, setClearArmed] = useState(false)

  // Limpar pede um segundo toque; a janela de confirmação desarma sozinha.
  useEffect(() => {
    if (!clearArmed) return
    const timer = window.setTimeout(() => setClearArmed(false), CLEAR_CONFIRM_WINDOW_MS)
    return () => window.clearTimeout(timer)
  }, [clearArmed])

  const handleClear = () => {
    const step = confirmationStep(clearArmed)
    setClearArmed(step.armed)
    if (step.run) void feed.clear()
  }

  const counts = useMemo(() => countByFilter(feed.events), [feed.events])
  const visible = useMemo(
    () => feed.events.filter(event => matchesFilter(event, filter) && matchesQuery(event, query)),
    [feed.events, filter, query],
  )
  const days = useMemo(() => groupByDay(visible), [visible])
  const hasMore = feed.events.length < feed.total
  const searching = query.trim().length > 0 || filter !== 'all'

  return (
    <main className="nx-page activity" aria-labelledby="activity-title">
      <div className="nx-page__inner">
        <header className="nx-page__header">
          <div>
            <h1 id="activity-title">Atividade</h1>
            <p>O que aconteceu no seu painel: o que você fez, o que o assistente fez e o que o dispositivo avisou.</p>
          </div>
          <ConfirmButton
            variant="toolbar"
            armed={clearArmed}
            idleLabel="Limpar atividade"
            armedLabel="Confirmar limpeza"
            disabled={feed.events.length === 0 || !connected}
            onClick={handleClear}
          />
        </header>

        {!connected && (
          <Notice kind="warning" className="activity__notice">
            Sem conexão com o Nexus Core. O histórico abaixo é o último carregado e atualiza sozinho quando a conexão voltar.
          </Notice>
        )}
        {feed.error && feed.phase !== 'error' && (
          <Notice kind="error" className="activity__notice">{feed.error}</Notice>
        )}

        <div className="activity__controls">
          <div className="activity-filters" role="radiogroup" aria-label="Filtrar atividade">
            {ACTIVITY_FILTERS.map(option => (
              <button
                key={option.key}
                type="button"
                role="radio"
                aria-checked={filter === option.key}
                className="activity-filter"
                data-tone={option.key === 'problems' && counts.problems > 0 ? 'alert' : undefined}
                onClick={() => setFilter(option.key)}
              >
                {option.label}
                <span className="activity-filter__count">{counts[option.key]}</span>
              </button>
            ))}
          </div>
          <label className="activity-search">
            <span className="nx-visually-hidden">Buscar na atividade</span>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" />
            </svg>
            <input
              type="search"
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder="Buscar…"
              autoComplete="off"
              spellCheck={false}
            />
          </label>
        </div>

        {feed.phase === 'loading' ? (
          <ActivitySkeleton />
        ) : feed.phase === 'error' ? (
          <div className="activity-empty" role="alert">
            <strong>Não foi possível carregar a atividade.</strong>
            <span>{connected ? 'Confira se o Nexus Core está em execução e tente de novo.' : 'O Nexus Core está desconectado. Ela volta sozinha quando a conexão voltar.'}</span>
            <button type="button" className="nx-btn" onClick={feed.reload} disabled={!connected}>Tentar novamente</button>
          </div>
        ) : days.length === 0 ? (
          <div className="activity-empty">
            <strong>{searching ? 'Nada encontrado.' : 'Nada por aqui ainda.'}</strong>
            <span>
              {searching
                ? 'Nenhuma atividade combina com o filtro ou a busca. Tente outro filtro.'
                : 'Mudanças no painel, pedidos ao assistente e o que o dispositivo avisa aparecem aqui, em tempo real.'}
            </span>
            {searching && (
              <button type="button" className="nx-btn" onClick={() => { setFilter('all'); setQuery('') }}>Ver tudo</button>
            )}
          </div>
        ) : (
          <div className="activity-days" role="log" aria-live="polite" aria-label="Linha do tempo da atividade">
            {days.map(day => (
              <section key={day.key} className="activity-day" aria-label={day.label}>
                <h2 className="activity-day__label">{day.label}</h2>
                <ul className="activity-list">
                  {day.events.map(event => <ActivityItem key={event.id} event={event} />)}
                </ul>
              </section>
            ))}
            {hasMore && (
              <button type="button" className="nx-btn activity__more" onClick={() => void feed.loadMore()} disabled={feed.loadingMore}>
                {feed.loadingMore ? 'Carregando…' : 'Mostrar mais antigos'}
              </button>
            )}
          </div>
        )}
      </div>
    </main>
  )
}
