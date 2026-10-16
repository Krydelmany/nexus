import type { ReactNode } from 'react'
import { eventTypeLabel, formatPercent, formatTime, pluralize, summarizeEvent } from './metricsFormatters'
import { formatCount } from './metricsSummary'
import type { MetricsData } from './metricsTypes'

interface TechnicalSectionProps {
  title: string
  summary: string
  children: ReactNode
}

interface MetricValueProps {
  label: string
  value: string
  note?: string
  tone?: 'default' | 'success' | 'warning' | 'danger'
}

const RISK_LEVELS = [
  { key: 'low', label: 'Baixo', tone: 'success' },
  { key: 'medium', label: 'Médio', tone: 'info' },
  { key: 'high', label: 'Alto', tone: 'warning' },
  { key: 'critical', label: 'Crítico', tone: 'danger' },
] as const

function TechnicalSection({ title, summary, children }: TechnicalSectionProps) {
  return (
    <details className="metrics-technical-section" data-metrics-section="true">
      <summary>
        <span>
          <strong>{title}</strong>
          <small>{summary}</small>
        </span>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 10l4 4 4-4" /></svg>
      </summary>
      <div className="metrics-section-content">{children}</div>
    </details>
  )
}

function MetricValue({ label, value, note, tone = 'default' }: MetricValueProps) {
  return (
    <div className={`metrics-value metrics-value-${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </div>
  )
}

function CountList({
  title,
  items,
  emptyLabel,
}: {
  title: string
  items: Array<{ label: string; value: string }>
  emptyLabel: string
}) {
  return (
    <div className="metrics-list-block">
      <h4>{title}</h4>
      {items.length > 0 ? (
        <ul className="metrics-count-list">
          {items.map(item => (
            <li key={item.label}><span>{item.label}</span><strong>{item.value}</strong></li>
          ))}
        </ul>
      ) : <p className="metrics-unavailable">{emptyLabel}</p>}
    </div>
  )
}

function RiskDistribution({ data }: { data?: NonNullable<MetricsData['llm']>['risk_distribution'] }) {
  const total = RISK_LEVELS.reduce((sum, level) => sum + (data?.[level.key] ?? 0), 0)
  return (
    <div className="metrics-list-block">
      <h4>Risco das ações · {pluralize(total, 'ação avaliada', 'ações avaliadas')}</h4>
      <div className="metrics-risk-bar" aria-label={`Distribuição de risco em ${total} ações`}>
        {total > 0 && RISK_LEVELS.map(level => {
          const value = data?.[level.key] ?? 0
          if (value === 0) return null
          return (
            <span
              key={level.key}
              className={`metrics-tone-${level.tone}`}
              style={{ width: `${(value / total) * 100}%` }}
              title={`${level.label}: ${value}`}
            />
          )
        })}
      </div>
      <div className="metrics-risk-legend">
        {RISK_LEVELS.map(level => (
          <span key={level.key} className={`metrics-tone-${level.tone}`}>
            <i aria-hidden="true" /> {level.label} <strong>{data?.[level.key] ?? 0}</strong>
          </span>
        ))}
      </div>
    </div>
  )
}

function AiDetails({ data }: { data: MetricsData }) {
  const llm = data.llm
  if (!llm) return <p className="metrics-unavailable">Nenhum pedido à IA nesta janela.</p>

  return (
    <>
      <div className="metrics-value-grid">
        <MetricValue label="Tempo médio de resposta" value={`${llm.latency_mean_ms} ms`} />
        <MetricValue label="Respostas mais lentas" value={`${llm.latency_p95_ms} ms`} note="95% terminam em até isso (p95)" />
        <MetricValue label="Tempo no modelo" value={`${llm.gemini_mean_ms} ms`} note="média só da IA" />
        <MetricValue
          label="Falhas"
          value={`${llm.errors} de ${llm.total}`}
          tone={llm.errors > 0 ? 'danger' : 'success'}
        />
        <MetricValue label="Texto enviado à IA" value={`${llm.tokens_in_mean} tokens`} note="média por pedido válido" />
        <MetricValue label="Texto recebido da IA" value={`${llm.tokens_out_mean} tokens`} note="média por pedido válido" />
        <MetricValue
          label="Ferramentas oferecidas"
          value={llm.tool_count_mean == null ? 'Sem dados' : llm.tool_count_mean.toFixed(1)}
          note={`medido em ${llm.instrumented_count ?? 0} de ${llm.total} pedidos`}
        />
      </div>

      <RiskDistribution data={llm.risk_distribution} />

      {(llm.cohorts?.length ?? 0) > 0 && (
        <div className="metrics-list-block">
          <h4>Modelo e versão das instruções</h4>
          <div className="metrics-cohort-list">
            {llm.cohorts?.map(cohort => (
              <article key={`${cohort.model}-${cohort.prompt_version}`}>
                <div>
                  <strong>{cohort.model}</strong>
                  <span>instruções v{cohort.prompt_version}</span>
                </div>
                <dl>
                  <div><dt>Pedidos</dt><dd>{cohort.total}</dd></div>
                  <div><dt>Falhas</dt><dd className={cohort.errors > 0 ? 'metrics-danger-text' : ''}>{cohort.errors}</dd></div>
                  <div><dt>Ferramentas</dt><dd>{cohort.tool_count_mean == null ? 'Sem dados' : cohort.tool_count_mean.toFixed(1)}</dd></div>
                  <div><dt>Tokens</dt><dd>{cohort.tokens_in_mean}</dd></div>
                  <div><dt>Tempo no modelo</dt><dd>{cohort.gemini_mean_ms} ms</dd></div>
                </dl>
              </article>
            ))}
          </div>
        </div>
      )}

      <CountList
        title="Plugins mais usados"
        emptyLabel="Nenhum plugin associado aos pedidos válidos."
        items={(llm.top_plugins ?? []).map(item => ({ label: item.plugin, value: pluralize(item.count, 'uso', 'usos') }))}
      />
    </>
  )
}

function RuntimeDetails({ data }: { data: MetricsData }) {
  const fastPath = data.fast_path
  const tick = data.tick
  return (
    <>
      <div className="metrics-detail-group">
        <h4>Comandos diretos</h4>
        {fastPath ? (
          <div className="metrics-value-grid">
            <MetricValue label="Ações" value={String(fastPath.total)} />
            <MetricValue label="Falhas" value={String(fastPath.errors)} tone={fastPath.errors > 0 ? 'danger' : 'success'} />
            <MetricValue label="Tempo médio de resposta" value={`${fastPath.latency_mean_ms} ms`} />
            <MetricValue label="Respostas mais lentas" value={`${fastPath.latency_p95_ms} ms`} note="95% terminam em até isso (p95)" />
          </div>
        ) : <p className="metrics-unavailable">Nenhuma ação direta nesta janela.</p>}
      </div>

      <CountList
        title="Comandos mais usados"
        emptyLabel="Nenhum comando direto registrado."
        items={(fastPath?.top_commands ?? []).map(item => ({ label: item.command, value: `${item.count}×` }))}
      />

      <div className="metrics-detail-group">
        <h4>Ciclos do sistema</h4>
        {tick ? (
          <div className="metrics-value-grid">
            <MetricValue label="Ciclos" value={String(tick.total)} />
            <MetricValue label="Duração média" value={`${tick.duration_mean_ms} ms`} />
            <MetricValue label="Ciclos mais lentos" value={`${tick.duration_p95_ms} ms`} note="95% terminam em até isso (p95)" />
            <MetricValue
              label="Ciclos com erro"
              value={formatPercent(tick.error_rate)}
              tone={tick.error_rate > 0 ? 'danger' : 'success'}
            />
          </div>
        ) : <p className="metrics-unavailable">Nenhum ciclo de runtime nesta janela.</p>}
      </div>

      <CountList
        title="Plugins mais lentos"
        emptyLabel="Nenhum plugin lento identificado."
        items={(tick?.slowest_plugins ?? []).map(item => ({ label: item.plugin, value: `${item.avg_max_ms} ms` }))}
      />
    </>
  )
}

function ExternalDetails({ data }: { data: MetricsData }) {
  const health = data.api_health
  if (!health) return <p className="metrics-unavailable">Nenhum serviço externo consultado nesta janela.</p>

  return (
    <>
      <div className="metrics-value-grid">
        <MetricValue label="Consultas" value={String(health.total)} />
        <MetricValue
          label="Bem-sucedidas"
          value={formatPercent(health.success_rate)}
          tone={health.success_rate >= 0.95 ? 'success' : health.success_rate >= 0.8 ? 'warning' : 'danger'}
        />
        <MetricValue label="Tempo médio de resposta" value={`${health.latency_mean_ms} ms`} />
        <MetricValue label="Respostas mais lentas" value={`${health.latency_p95_ms} ms`} note="95% terminam em até isso (p95)" />
      </div>

      <div className="metrics-list-block">
        <h4>Serviços consultados</h4>
        {health.by_domain.length > 0 ? (
          <div className="metrics-domain-list">
            {health.by_domain.map(domain => (
              <article key={domain.domain}>
                <strong>{domain.domain}</strong>
                <span className="metrics-success-text">{domain.ok} ok</span>
                <span className={domain.fail > 0 ? 'metrics-danger-text' : ''}>{pluralize(domain.fail, 'falha', 'falhas')}</span>
                <span>{domain.avg_ms} ms em média</span>
              </article>
            ))}
          </div>
        ) : <p className="metrics-unavailable">Nenhum domínio identificado.</p>}
      </div>
    </>
  )
}

function EventsDetails({ events }: { events: Array<Record<string, unknown>> }) {
  if (events.length === 0) return <p className="metrics-unavailable">Nenhum evento recente nesta janela.</p>

  return (
    <div className="metrics-event-list">
      {events.map((event, index) => (
        <details className="metrics-event-row" key={`${String(event.ts)}-${String(event.type)}-${index}`}>
          <summary data-event-summary="true">
            <time dateTime={typeof event.ts === 'string' ? event.ts : undefined}>{formatTime(event.ts)}</time>
            <span className={`metrics-event-badge metrics-event-${String(event.type ?? 'unknown')}`}>
              {eventTypeLabel(event.type)}
            </span>
            <span className="metrics-event-description">{summarizeEvent(event)}</span>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18l6-6-6-6" /></svg>
          </summary>
          <div className="metrics-event-payload">
            <span>Dados completos do evento</span>
            <pre>{JSON.stringify(event, null, 2)}</pre>
          </div>
        </details>
      ))}
    </div>
  )
}

export function MetricsTechnicalDetails({ data }: { data: MetricsData }) {
  return (
    <section className="metrics-details metrics-enter" aria-labelledby="details-title">
      <div className="metrics-details-heading">
        <h2 id="details-title" className="metrics-section-title">Detalhes</h2>
        <p>Abra um bloco para ver os números completos.</p>
      </div>

      <div className="metrics-details-stack">
        <TechnicalSection
          title="Inteligência artificial"
          summary={`${pluralize(data.llm?.total ?? 0, 'pedido', 'pedidos')} · ${pluralize(data.llm?.errors ?? 0, 'falha', 'falhas')}`}
        >
          <AiDetails data={data} />
        </TechnicalSection>
        <TechnicalSection
          title="Dispositivo"
          summary={`${pluralize(data.fast_path?.total ?? 0, 'ação', 'ações')} · ${formatCount(data.tick?.total ?? 0)} ${(data.tick?.total ?? 0) === 1 ? 'ciclo' : 'ciclos'} do sistema`}
        >
          <RuntimeDetails data={data} />
        </TechnicalSection>
        <TechnicalSection
          title="Serviços externos"
          summary={`${pluralize(data.api_health?.total ?? 0, 'consulta', 'consultas')} · ${formatPercent(data.api_health?.success_rate ?? 1)} bem-sucedidas`}
        >
          <ExternalDetails data={data} />
        </TechnicalSection>
        <TechnicalSection
          title="Últimos eventos"
          summary={`${pluralize(data.recent_events?.length ?? 0, 'evento', 'eventos')} recentes`}
        >
          <EventsDetails events={data.recent_events ?? []} />
        </TechnicalSection>
      </div>
    </section>
  )
}
