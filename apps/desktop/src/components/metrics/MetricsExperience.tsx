import { useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { MetricsHelpDialog } from './MetricsHelpDialog'
import { MetricsTechnicalDetails } from './MetricsDetails'
import { formatPercent, formatTime, pluralize } from './metricsFormatters'
import { formatCount, healthSummary } from './metricsSummary'
import type { MetricsData, MetricsState } from './metricsTypes'
import './metrics.css'
import './metrics-clarity.css'

interface MetricsExperienceProps {
  state: MetricsState
  onRetry: () => void
  onRefresh: () => void
}

const RISK_LEVELS = [
  { key: 'low', label: 'Baixo', tone: 'success' },
  { key: 'medium', label: 'Médio', tone: 'info' },
  { key: 'high', label: 'Alto', tone: 'warning' },
  { key: 'critical', label: 'Crítico', tone: 'danger' },
] as const

function themeVariables(T: ReturnType<typeof useTheme>['T']): CSSProperties {
  return {
    '--metrics-bg': T.bg,
    '--metrics-surface': T.s1,
    '--metrics-surface-raised': T.s2,
    '--metrics-surface-soft': T.s3,
    '--metrics-border': T.border,
    '--metrics-border-strong': T.borderV,
    '--metrics-text': T.t1,
    '--metrics-muted': T.t2,
    // Textos de apoio em métricas costumam conter dados importantes; t2 mantém
    // uma hierarquia visual sem perder legibilidade nos temas claros e escuros.
    '--metrics-subdued': T.t2,
    '--metrics-faint': T.t3,
    '--metrics-info': T.cyan,
    '--metrics-success': T.green,
    '--metrics-warning': T.amber,
    '--metrics-danger': T.rose,
    '--metrics-sans': T.sans,
    '--metrics-mono': T.mono,
    '--metrics-shadow': T.shadow,
  } as CSSProperties
}

function RefreshIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M20 11a8 8 0 10-2.34 5.66" />
      <path d="M20 4v7h-7" />
    </svg>
  )
}

function Header({
  data,
  onRefresh,
  refreshing,
  lastRefresh,
}: {
  data: MetricsData
  onRefresh: () => void
  refreshing: boolean
  lastRefresh?: Date | null
}) {
  const period = data.period
  const health = healthSummary(data)
  return (
    <header className="metrics-top metrics-enter">
      <div className="metrics-top__copy">
        <h1>Como o Nexus está funcionando</h1>
        <p className="metrics-status" data-tone={health.tone}>
          <span className="metrics-status__icon" aria-hidden="true">
            {health.tone === 'good' ? (
              <svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
            ) : (
              <svg viewBox="0 0 24 24"><path d="M12 7v6M12 17h.01" /></svg>
            )}
          </span>
          <span><strong>{health.title}.</strong> {health.detail}</span>
        </p>
        {period && (
          <p className="metrics-basis">
            Baseado em <strong>{formatCount(period.event_count)} {period.event_count === 1 ? 'evento observado' : 'eventos observados'}</strong>,
            de {formatTime(period.first)} até {formatTime(period.last)}.
          </p>
        )}
      </div>
      <div className="metrics-refresh-group">
        {lastRefresh && (
          <span>Atualizado às {lastRefresh.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}</span>
        )}
        <button
          type="button"
          className="nx-btn metrics-refresh"
          onClick={onRefresh}
          disabled={refreshing}
          data-refreshing={refreshing || undefined}
        >
          <RefreshIcon />
          {refreshing ? 'Atualizando…' : 'Atualizar'}
        </button>
      </div>
    </header>
  )
}

function CardIcon({ children }: { children: React.ReactNode }) {
  return (
    <span className="metrics-card__icon" aria-hidden="true">
      <svg viewBox="0 0 24 24">{children}</svg>
    </span>
  )
}

function unit(count: number, singular: string, plural: string): string {
  return count === 1 ? singular : plural
}

function SummaryCards({ data }: { data: MetricsData }) {
  const llm = data.llm
  const aiTotal = llm?.total ?? 0
  const aiErrors = llm?.errors ?? 0
  const validCalls = Math.max(aiTotal - aiErrors, 0)
  const cohort = llm?.cohorts?.[0]
  const layoutChanges = data.layout?.total ?? 0
  const widgetCount = data.layout?.current_widget_count ?? null
  const deviceActions = data.fast_path?.total ?? 0
  const apiTotal = data.api_health?.total ?? 0
  const apiFailures = (data.api_health?.by_domain ?? []).reduce((total, domain) => total + domain.fail, 0)

  return (
    <section className="metrics-summary metrics-enter" aria-labelledby="summary-title">
      <h2 id="summary-title" className="metrics-section-title">Resumo da atividade</h2>

      <div className="metrics-cards">
        <article className="metrics-card" data-tone={aiErrors > 0 ? 'attention' : undefined}>
          <header>
            <CardIcon><path d="M12 3c.7 5.2 3.9 8.4 9 9-5.1.6-8.3 3.8-9 9-.7-5.2-3.9-8.4-9-9 5.1-.6 8.3-3.8 9-9Z" /></CardIcon>
            <h3>Pedidos à IA</h3>
          </header>
          <p className="metrics-card__value"><strong>{formatCount(aiTotal)}</strong><span>{unit(aiTotal, 'pedido', 'pedidos')}</span></p>
          <p className="metrics-card__note">
            {aiErrors > 0 ? pluralize(aiErrors, 'falhou', 'falharam') : 'Nenhum falhou'}
            {cohort ? ` · modelo ${cohort.model}` : ''}
          </p>
        </article>

        <article className="metrics-card">
          <header>
            <CardIcon><path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6l7-3Z" /><path d="M9 12l2 2 4-4" /></CardIcon>
            <h3>Aprovação automática</h3>
          </header>
          <p className="metrics-card__value"><strong>{formatPercent(llm?.auto_approve_rate ?? 0)}</strong><span>aprovadas</span></p>
          <p className="metrics-card__note">Sem pedir confirmação, entre {pluralize(validCalls, 'pedido válido', 'pedidos válidos')}</p>
          <RiskSummary distribution={llm?.risk_distribution} />
        </article>

        <article className="metrics-card">
          <header>
            <CardIcon><rect x="3" y="4" width="8" height="16" rx="2" /><rect x="13" y="4" width="8" height="7" rx="2" /><rect x="13" y="13" width="8" height="7" rx="2" /></CardIcon>
            <h3>Mudanças no painel</h3>
          </header>
          <p className="metrics-card__value"><strong>{formatCount(layoutChanges)}</strong><span>{unit(layoutChanges, 'alteração', 'alterações')}</span></p>
          <p className="metrics-card__note">
            {widgetCount === null ? 'Contagem atual indisponível' : `${pluralize(widgetCount, 'widget', 'widgets')} no painel agora`}
          </p>
        </article>

        <article className="metrics-card" data-tone={apiFailures > 0 ? 'attention' : undefined}>
          <header>
            <CardIcon><rect x="3" y="5" width="18" height="12" rx="2" /><path d="M8 21h8M12 17v4" /></CardIcon>
            <h3>Atividade do dispositivo</h3>
          </header>
          <p className="metrics-card__value"><strong>{formatCount(deviceActions)}</strong><span>{unit(deviceActions, 'ação', 'ações')}</span></p>
          <p className="metrics-card__note">
            {pluralize(apiTotal, 'consulta externa', 'consultas externas')}
            {apiFailures > 0 ? ` · ${pluralize(apiFailures, 'falhou', 'falharam')}` : ''}
          </p>
        </article>
      </div>
    </section>
  )
}

function RiskSummary({ distribution }: { distribution?: NonNullable<MetricsData['llm']>['risk_distribution'] }) {
  const total = RISK_LEVELS.reduce((sum, level) => sum + (distribution?.[level.key] ?? 0), 0)
  if (total === 0) return null
  const parts = RISK_LEVELS.filter(level => (distribution?.[level.key] ?? 0) > 0)
  return (
    <div className="metrics-risk" aria-label={`Risco classificado em ${pluralize(total, 'ação', 'ações')}`}>
      <div className="metrics-risk__bar">
        {parts.map(level => (
          <span
            key={level.key}
            className={`metrics-tone-${level.tone}`}
            style={{ flexGrow: distribution?.[level.key] ?? 0 }}
            title={`Risco ${level.label.toLowerCase()}: ${distribution?.[level.key] ?? 0}`}
          />
        ))}
      </div>
      <p>
        {pluralize(total, 'ação avaliada', 'ações avaliadas')}:{' '}
        {parts.map(level => `${distribution?.[level.key]} de risco ${level.label.toLowerCase()}`).join(', ')}
      </p>
    </div>
  )
}

function StateHeader() {
  return (
    <header className="metrics-top metrics-enter">
      <div className="metrics-top__copy">
        <h1>Como o Nexus está funcionando</h1>
        <p className="metrics-basis">Um resumo do que o Nexus fez recentemente.</p>
      </div>
    </header>
  )
}

function EmptyState() {
  return (
    <>
      <StateHeader />
      <section className="metrics-state-card metrics-enter">
        <span className="metrics-state-mark" aria-hidden="true">○</span>
        <h2>Ainda não há eventos</h2>
        <p>Use o Nexus normalmente. O resumo da atividade aparece aqui automaticamente.</p>
      </section>
    </>
  )
}

function InitialError({ onRetry }: { onRetry: () => void }) {
  return (
    <>
      <StateHeader />
      <section className="metrics-state-card metrics-state-error metrics-enter" role="alert">
        <span className="metrics-state-mark" aria-hidden="true">!</span>
        <h2>Não foi possível carregar as métricas</h2>
        <p>Verifique se o Nexus Core está disponível e tente novamente.</p>
        <button type="button" className="metrics-primary-button nx-btn nx-btn--primary" onClick={onRetry}>Tentar novamente</button>
      </section>
    </>
  )
}

function MetricsSkeleton() {
  return (
    <div className="metrics-skeleton" role="status" aria-live="polite">
      <span className="metrics-visually-hidden">Carregando métricas</span>
      <header className="metrics-skeleton-header">
        <span className="metrics-skeleton-line metrics-skeleton-eyebrow" />
        <span className="metrics-skeleton-line metrics-skeleton-title" />
        <span className="metrics-skeleton-line metrics-skeleton-copy" />
      </header>
      <section className="metrics-skeleton-operation">
        <h2 className="metrics-section-title">Resumo da atividade</h2>
        <div className="metrics-cards">
          {Array.from({ length: 4 }, (_, index) => (
            <div className="metrics-skeleton-card" data-skeleton-evidence="true" key={index}>
              <span className="metrics-skeleton-line metrics-skeleton-label" />
              <span className="metrics-skeleton-line metrics-skeleton-value" />
              <span className="metrics-skeleton-line metrics-skeleton-note" />
            </div>
          ))}
        </div>
      </section>
      <section className="metrics-skeleton-sections">
        {Array.from({ length: 4 }, (_, index) => (
          <div className="metrics-skeleton-section" data-skeleton-section="true" key={index}>
            <span className="metrics-skeleton-line metrics-skeleton-section-title" />
            <span className="metrics-skeleton-line metrics-skeleton-section-note" />
          </div>
        ))}
      </section>
    </div>
  )
}

export function MetricsExperience({
  state,
  onRetry,
  onRefresh,
}: MetricsExperienceProps) {
  const { T } = useTheme()
  const [helpOpen, setHelpOpen] = useState(false)
  const helpButtonRef = useRef<HTMLButtonElement>(null)

  return (
    <main
      className="metrics-page nexus-scroll"
      style={themeVariables(T)}
      aria-busy={state.phase === 'initial-loading'}
    >
      <div className="metrics-page-inner">
        {state.phase === 'initial-loading' && <MetricsSkeleton />}
        {state.phase === 'empty' && <EmptyState />}
        {state.phase === 'initial-error' && <InitialError onRetry={onRetry} />}
        {state.phase === 'ready' && state.data && (
          <>
            <Header
              data={state.data}
              onRefresh={onRefresh}
              refreshing={state.refreshing}
              lastRefresh={state.lastRefresh}
            />
            {state.refreshError && (
              <div className="metrics-refresh-warning" role="status">
                <span aria-hidden="true">!</span>
                <p><strong>Atualização indisponível.</strong> Dados anteriores preservados.</p>
                <button type="button" className="nx-btn nx-btn--soft" onClick={onRefresh}>Tentar novamente</button>
              </div>
            )}
            <SummaryCards data={state.data} />
            <MetricsTechnicalDetails data={state.data} />
          </>
        )}
      </div>

      <button
        ref={helpButtonRef}
        type="button"
        className="metrics-help-button"
        aria-label="Entender as métricas"
        aria-haspopup="dialog"
        aria-expanded={helpOpen}
        onClick={() => setHelpOpen(true)}
      >
        ?
      </button>
      <MetricsHelpDialog
        open={helpOpen}
        onClose={() => setHelpOpen(false)}
        returnFocusRef={helpButtonRef}
      />
    </main>
  )
}
