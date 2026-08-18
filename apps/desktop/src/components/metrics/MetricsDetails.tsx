import type { ReactNode } from 'react'
import { eventTypeLabel, formatPercent, formatTime, pluralize, summarizeEvent } from './metricsFormatters'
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
      <h4>Distribuição de risco · {pluralize(total, 'ação classificada', 'ações classificadas')}</h4>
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
  if (!llm) return <p className="metrics-unavailable">Nenhuma chamada de IA nesta janela.</p>

  return (
    <>
      <div className="metrics-value-grid">
        <MetricValue label="Latência média" value={`${llm.latency_mean_ms} ms`} />
        <MetricValue label="p95" value={`${llm.latency_p95_ms} ms`} />
        <MetricValue label="Gemini" value={`${llm.gemini_mean_ms} ms`} note="média do modelo" />
        <MetricValue
          label="Erros"
          value={`${llm.errors}/${llm.total}`}
          tone={llm.errors > 0 ? 'danger' : 'success'}
        />
        <MetricValue label="Tokens de entrada" value={String(llm.tokens_in_mean)} note="média por chamada válida" />
        <MetricValue label="Tokens de saída" value={String(llm.tokens_out_mean)} note="média por chamada válida" />
        <MetricValue
          label="Schemas de ferramentas"
          value={llm.tool_count_mean == null ? '—' : llm.tool_count_mean.toFixed(1)}
          note={`${llm.instrumented_count ?? 0}/${llm.total} chamadas instrumentadas`}
        />
      </div>

      <RiskDistribution data={llm.risk_distribution} />

      {(llm.cohorts?.length ?? 0) > 0 && (
        <div className="metrics-list-block">
          <h4>Modelo e versão do prompt</h4>
          <div className="metrics-cohort-list">
            {llm.cohorts?.map(cohort => (
              <article key={`${cohort.model}-${cohort.prompt_version}`}>
                <div>
                  <strong>{cohort.model}</strong>
                  <span>prompt v{cohort.prompt_version}</span>
                </div>
                <dl>
                  <div><dt>Chamadas</dt><dd>{cohort.total}</dd></div>
                  <div><dt>Erros</dt><dd className={cohort.errors > 0 ? 'metrics-danger-text' : ''}>{cohort.errors}</dd></div>
                  <div><dt>Schemas</dt><dd>{cohort.tool_count_mean == null ? '—' : cohort.tool_count_mean.toFixed(1)}</dd></div>
                  <div><dt>Tokens</dt><dd>{cohort.tokens_in_mean}</dd></div>
                  <div><dt>Gemini</dt><dd>{cohort.gemini_mean_ms} ms</dd></div>
                </dl>
              </article>
            ))}
          </div>
        </div>
      )}

      <CountList
        title="Plugins mais usados"
        emptyLabel="Nenhum plugin associado às chamadas válidas."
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
        <h4>Fast path</h4>
        {fastPath ? (
          <div className="metrics-value-grid">
            <MetricValue label="Ações" value={String(fastPath.total)} />
            <MetricValue label="Erros" value={String(fastPath.errors)} tone={fastPath.errors > 0 ? 'danger' : 'success'} />
            <MetricValue label="Latência média" value={`${fastPath.latency_mean_ms} ms`} />
            <MetricValue label="p95" value={`${fastPath.latency_p95_ms} ms`} />
          </div>
        ) : <p className="metrics-unavailable">Nenhuma ação direta nesta janela.</p>}
      </div>

      <CountList
        title="Comandos do device"
        emptyLabel="Nenhum comando direto registrado."
        items={(fastPath?.top_commands ?? []).map(item => ({ label: item.command, value: `${item.count}×` }))}
      />

      <div className="metrics-detail-group">
        <h4>Runtime e ticks</h4>
        {tick ? (
          <div className="metrics-value-grid">
            <MetricValue label="Ciclos" value={String(tick.total)} />
            <MetricValue label="Média" value={`${tick.duration_mean_ms} ms`} />
            <MetricValue label="p95" value={`${tick.duration_p95_ms} ms`} />
            <MetricValue
              label="Taxa de erro"
              value={formatPercent(tick.error_rate)}
              tone={tick.error_rate > 0 ? 'danger' : 'success'}
            />
          </div>
        ) : <p className="metrics-unavailable">Nenhum ciclo de runtime nesta janela.</p>}
      </div>

      <CountList
        title="Plugins mais lentos no tick"
        emptyLabel="Nenhum plugin lento identificado."
        items={(tick?.slowest_plugins ?? []).map(item => ({ label: item.plugin, value: `${item.avg_max_ms} ms` }))}
      />
    </>
  )
}

function ExternalDetails({ data }: { data: MetricsData }) {
  const health = data.api_health
  if (!health) return <p className="metrics-unavailable">Nenhuma integração externa observada nesta janela.</p>

  return (
    <>
      <div className="metrics-value-grid">
        <MetricValue label="Consultas" value={String(health.total)} />
        <MetricValue
          label="Sucesso"
          value={formatPercent(health.success_rate)}
          tone={health.success_rate >= 0.95 ? 'success' : health.success_rate >= 0.8 ? 'warning' : 'danger'}
        />
        <MetricValue label="Latência média" value={`${health.latency_mean_ms} ms`} />
        <MetricValue label="p95" value={`${health.latency_p95_ms} ms`} />
      </div>

      <div className="metrics-list-block">
        <h4>Serviços consultados</h4>
        {health.by_domain.length > 0 ? (
          <div className="metrics-domain-list">
            {health.by_domain.map(domain => (
              <article key={domain.domain}>
                <strong>{domain.domain}</strong>
                <span className="metrics-success-text">{domain.ok} OK</span>
                <span className={domain.fail > 0 ? 'metrics-danger-text' : ''}>{domain.fail} falhas</span>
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
            <span>Payload completo</span>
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
      <div className="metrics-section-heading metrics-details-heading">
        <div>
          <span className="metrics-eyebrow">Sob demanda</span>
          <h2 id="details-title">Detalhes técnicos</h2>
        </div>
        <p>Abra apenas o bloco necessário durante a análise.</p>
      </div>

      <div className="metrics-details-stack">
        <TechnicalSection
          title="IA e governança"
          summary={`${pluralize(data.llm?.total ?? 0, 'chamada', 'chamadas')} · ${pluralize(data.llm?.errors ?? 0, 'erro', 'erros')}`}
        >
          <AiDetails data={data} />
        </TechnicalSection>
        <TechnicalSection
          title="Device e runtime"
          summary={`${pluralize(data.fast_path?.total ?? 0, 'ação', 'ações')} · ${pluralize(data.tick?.total ?? 0, 'ciclo', 'ciclos')}`}
        >
          <RuntimeDetails data={data} />
        </TechnicalSection>
        <TechnicalSection
          title="Integrações externas"
          summary={`${pluralize(data.api_health?.total ?? 0, 'consulta', 'consultas')} · ${formatPercent(data.api_health?.success_rate ?? 1)} de sucesso`}
        >
          <ExternalDetails data={data} />
        </TechnicalSection>
        <TechnicalSection
          title="Eventos recentes"
          summary={`${pluralize(data.recent_events?.length ?? 0, 'evento exibido', 'eventos exibidos')} · payloads recolhidos`}
        >
          <EventsDetails events={data.recent_events ?? []} />
        </TechnicalSection>
      </div>
    </section>
  )
}
