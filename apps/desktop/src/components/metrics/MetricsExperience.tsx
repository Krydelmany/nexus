import { useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { MetricsHelpDialog } from './MetricsHelpDialog'
import { MetricsTechnicalDetails } from './MetricsDetails'
import { formatPercent, formatTime, pluralize } from './metricsFormatters'
import type { MetricsData, MetricsState } from './metricsTypes'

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
  return (
    <header className="metrics-header metrics-enter">
      <div>
        <span className="metrics-eyebrow">Observabilidade · últimos 2.000 eventos</span>
        <h1>O que o Nexus observou</h1>
        <p>Uma leitura da operação recente, da decisão até o runtime.</p>
        {period && (
          <p className="metrics-sample">
            <strong>{pluralize(period.event_count, 'evento observado', 'eventos observados')}</strong>
            <span aria-hidden="true">·</span>
            <span>{formatTime(period.first)} → {formatTime(period.last)}</span>
          </p>
        )}
      </div>
      <div className="metrics-refresh-group">
        {lastRefresh && (
          <span>Atualizado às {lastRefresh.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}</span>
        )}
        <button
          type="button"
          className="metrics-secondary-button"
          onClick={onRefresh}
          disabled={refreshing}
        >
          <RefreshIcon />
          {refreshing ? 'Atualizando…' : 'Atualizar agora'}
        </button>
      </div>
    </header>
  )
}

function EvidenceStrip({ data }: { data: MetricsData }) {
  const llm = data.llm
  const validCalls = Math.max((llm?.total ?? 0) - (llm?.errors ?? 0), 0)
  const cohort = llm?.cohorts?.[0]
  const layoutChanges = data.layout?.total ?? 0
  const widgetCount = data.layout?.current_widget_count ?? null
  const apiFailures = (data.api_health?.by_domain ?? []).reduce((total, domain) => total + domain.fail, 0)

  return (
    <section className="metrics-operation metrics-enter" aria-labelledby="operation-title">
      <div className="metrics-section-heading">
        <div>
          <span className="metrics-eyebrow">Evidências ponta a ponta</span>
          <h2 id="operation-title">Operação recente</h2>
        </div>
        <p>Camadas observadas na mesma janela; não representam uma única transação.</p>
      </div>

      <div className="metrics-evidence-strip">
        <article className="metrics-evidence-card metrics-evidence-info">
          <div className="metrics-evidence-index">01</div>
          <div className="metrics-evidence-copy">
            <span>Orquestração por IA</span>
            <strong>{pluralize(llm?.total ?? 0, 'chamada', 'chamadas')}</strong>
            <p>
              {pluralize(llm?.errors ?? 0, 'erro', 'erros')}
              {cohort ? ` · ${cohort.model} · prompt v${cohort.prompt_version}` : ' · modelo não observado'}
            </p>
          </div>
        </article>

        <article className="metrics-evidence-card">
          <div className="metrics-evidence-index">02</div>
          <div className="metrics-evidence-copy">
            <span>Decisão e governança</span>
            <strong>{formatPercent(llm?.auto_approve_rate ?? 0)} em {pluralize(validCalls, 'chamada', 'chamadas')}</strong>
            <p>autoaprovadas entre chamadas válidas</p>
            <RiskDots distribution={llm?.risk_distribution} />
          </div>
        </article>

        <article className="metrics-evidence-card">
          <div className="metrics-evidence-index">03</div>
          <div className="metrics-evidence-copy">
            <span>Aplicação</span>
            <strong>{pluralize(layoutChanges, 'alteração', 'alterações')}</strong>
            <p>{widgetCount === null ? 'estado atual indisponível' : `${pluralize(widgetCount, 'widget', 'widgets')} agora`}</p>
          </div>
        </article>

        <article className={`metrics-evidence-card ${apiFailures > 0 ? 'metrics-evidence-warning' : 'metrics-evidence-success'}`}>
          <div className="metrics-evidence-index">04</div>
          <div className="metrics-evidence-copy">
            <span>Operação</span>
            <strong>{pluralize(data.fast_path?.total ?? 0, 'ação no device', 'ações no device')}</strong>
            <p>
              {pluralize(data.tick?.total ?? 0, 'ciclo', 'ciclos')} · {pluralize(data.api_health?.total ?? 0, 'consulta externa', 'consultas externas')}
            </p>
          </div>
        </article>
      </div>
    </section>
  )
}

function RiskDots({ distribution }: { distribution?: NonNullable<MetricsData['llm']>['risk_distribution'] }) {
  const total = RISK_LEVELS.reduce((sum, level) => sum + (distribution?.[level.key] ?? 0), 0)
  return (
    <div className="metrics-risk-dots" aria-label={`Risco classificado em ${pluralize(total, 'ação', 'ações')}`}>
      <span className="metrics-risk-total">{pluralize(total, 'ação classificada', 'ações classificadas')}:</span>
      {RISK_LEVELS.map(level => {
        const value = distribution?.[level.key] ?? 0
        return (
          <span key={level.key} className={`metrics-risk-dot metrics-tone-${level.tone}`} title={`${level.label}: ${value}`}>
            <i aria-hidden="true" />
            {value}
          </span>
        )
      })}
    </div>
  )
}

function StateHeader() {
  return (
    <header className="metrics-header metrics-enter">
      <div>
        <span className="metrics-eyebrow">Observabilidade · últimos 2.000 eventos</span>
        <h1>O que o Nexus observou</h1>
        <p>Uma leitura da operação recente, da decisão até o runtime.</p>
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
        <p>Use o Nexus normalmente. As evidências desta janela aparecerão aqui automaticamente.</p>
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
        <button type="button" className="metrics-primary-button" onClick={onRetry}>Tentar novamente</button>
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
        <div className="metrics-section-heading">
          <div>
            <span className="metrics-eyebrow">Evidências ponta a ponta</span>
            <h2>Operação recente</h2>
          </div>
        </div>
        <div className="metrics-evidence-strip">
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
                <button type="button" onClick={onRefresh}>Tentar novamente</button>
              </div>
            )}
            <EvidenceStrip data={state.data} />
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
