import { useEffect, useState, useCallback } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import type { Theme } from '../../themes'
import { SERVER_URL } from '../../config'

const REFRESH_INTERVAL = 15_000

interface MetricsData {
  empty?: boolean
  period?: { first: string; last: string; event_count: number }
  llm?: {
    total: number; errors: number; auto_approve_rate: number
    latency_mean_ms: number; latency_p95_ms: number; gemini_mean_ms: number
    tokens_in_mean: number; tokens_out_mean: number
    top_plugins: { plugin: string; count: number }[]
  }
  fast_path?: {
    total: number; errors: number
    latency_mean_ms: number; latency_p95_ms: number
    top_commands: { command: string; count: number }[]
  }
  tick?: {
    total: number; error_rate: number
    duration_mean_ms: number; duration_p95_ms: number
    slowest_plugins: { plugin: string; avg_max_ms: number }[]
  }
  api_health?: {
    total: number; success_rate: number
    latency_mean_ms: number; latency_p95_ms: number
    by_domain: { domain: string; ok: number; fail: number; avg_ms: number }[]
  }
  recent_events?: Record<string, unknown>[]
}

function StatCard({ label, value, sub, accent, T }: {
  label: string; value: string; sub?: string; accent?: string; T: Theme
}) {
  return (
    <div style={{
      background: T.s1,
      border: `1px solid ${T.border}`,
      borderRadius: 10,
      padding: '14px 16px',
      display: 'flex',
      flexDirection: 'column',
      gap: 4,
    }}>
      <span style={{ fontSize: 10, color: T.t3, letterSpacing: '0.06em', textTransform: 'uppercase' }}>{label}</span>
      <span style={{ fontSize: 22, fontWeight: 600, color: accent || T.t1, fontFamily: T.mono, lineHeight: 1.1 }}>{value}</span>
      {sub && <span style={{ fontSize: 11, color: T.t3 }}>{sub}</span>}
    </div>
  )
}

function Section({ title, children, T }: { title: string; children: React.ReactNode; T: Theme }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <h3 style={{
        fontSize: 10,
        fontWeight: 600,
        textTransform: 'uppercase',
        letterSpacing: '0.12em',
        color: T.t3,
        margin: 0,
      }}>{title}</h3>
      {children}
    </div>
  )
}

function BarRow({ label, value, max, unit = 'ms', color, T }: {
  label: string; value: number; max: number; unit?: string; color?: string; T: Theme
}) {
  const pct = max > 0 ? Math.min((value / max) * 100, 100) : 0
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
      <span style={{ fontSize: 11, width: 140, flexShrink: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: T.t2 }}>{label}</span>
      <div style={{ flex: 1, height: 4, borderRadius: 2, background: T.s3 }}>
        <div style={{ height: '100%', borderRadius: 2, width: `${pct}%`, background: color || T.violet, transition: 'width 0.3s ease' }} />
      </div>
      <span style={{ fontSize: 11, width: 56, textAlign: 'right', fontFamily: T.mono, color: T.t2 }}>{value}{unit}</span>
    </div>
  )
}

const EVENT_COLORS: Record<string, keyof Theme> = {
  llm_call:       'violet',
  user_action:    'green',
  tick_cycle:     't3',
  api_health:     'cyan',
  layout_applied: 'amber',
  layout_change:  'cyan',
  widget_approved:'green',
  widget_rejected:'rose',
  llm_retry:      'amber',
}

function EventBadge({ type, T }: { type: string; T: Theme }) {
  const key = EVENT_COLORS[type]
  const color = key ? (T[key] as string) : T.t3
  return (
    <span style={{
      fontSize: 10,
      padding: '2px 6px',
      borderRadius: 4,
      fontFamily: T.mono,
      background: `${color}18`,
      color,
      border: `1px solid ${color}30`,
      flexShrink: 0,
    }}>
      {type}
    </span>
  )
}

function fmtTime(isoTs: string): string {
  try {
    return new Date(isoTs).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return isoTs
  }
}

function fmtPct(rate: number): string {
  return `${(rate * 100).toFixed(1)}%`
}

export function MetricsPanel() {
  const { T } = useTheme()
  const [data, setData] = useState<MetricsData | null>(null)
  const [loading, setLoading] = useState(true)
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null)
  const [countdown, setCountdown] = useState(REFRESH_INTERVAL / 1000)

  const fetchMetrics = useCallback(async () => {
    try {
      const res = await fetch(`${SERVER_URL}/api/metrics?tail=2000`)
      if (res.ok) setData(await res.json())
    } catch {
      // servidor offline — mantém dados anteriores
    } finally {
      setLoading(false)
      setLastRefresh(new Date())
      setCountdown(REFRESH_INTERVAL / 1000)
    }
  }, [])

  useEffect(() => {
    fetchMetrics()
    const interval = setInterval(fetchMetrics, REFRESH_INTERVAL)
    return () => clearInterval(interval)
  }, [fetchMetrics])

  useEffect(() => {
    const t = setInterval(() => setCountdown(c => Math.max(0, c - 1)), 1000)
    return () => clearInterval(t)
  }, [lastRefresh])

  if (loading) {
    return (
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: T.t3 }}>
        <span style={{ fontSize: 13 }}>Carregando métricas...</span>
      </div>
    )
  }

  if (!data || data.empty) {
    return (
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 8, color: T.t3 }}>
        <span style={{ fontSize: 13 }}>Nenhuma métrica ainda.</span>
        <span style={{ fontSize: 11 }}>Use o sistema normalmente — os dados aparecem aqui automaticamente.</span>
      </div>
    )
  }

  const { llm, fast_path, tick, api_health, recent_events, period } = data

  const maxPluginCount = Math.max(...(llm?.top_plugins.map(p => p.count) ?? [1]))
  const maxCmdCount = Math.max(...(fast_path?.top_commands.map(c => c.count) ?? [1]))
  const maxDomainMs = Math.max(...(api_health?.by_domain.map(d => d.avg_ms) ?? [1]))

  const cardStyle = {
    background: T.s1,
    border: `1px solid ${T.border}`,
    borderRadius: 10,
    padding: '14px 16px',
    display: 'flex',
    flexDirection: 'column' as const,
    gap: 14,
  }

  const dividerStyle = {
    borderTop: `1px solid ${T.border}`,
    paddingTop: 12,
    display: 'flex',
    flexDirection: 'column' as const,
    gap: 8,
  }

  return (
    <div style={{ flex: 1, overflowY: 'auto', padding: 24, background: T.bg, display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 14, fontWeight: 600, color: T.t1 }}>Métricas do Sistema</h2>
          {period && (
            <p style={{ margin: '3px 0 0', fontSize: 11, color: T.t3 }}>
              {period.event_count} eventos · {fmtTime(period.first)} → {fmtTime(period.last)}
            </p>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 11, color: T.t3 }}>Atualiza em {countdown}s</span>
          <button
            onClick={fetchMetrics}
            style={{
              padding: '5px 12px',
              borderRadius: 7,
              fontSize: 11,
              fontWeight: 500,
              background: T.s2,
              color: T.t2,
              border: `1px solid ${T.border}`,
              cursor: 'pointer',
            }}
          >
            Atualizar agora
          </button>
        </div>
      </div>

      {/* Summary cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 10 }}>
        <StatCard T={T} label="Chamadas LLM" value={String(llm?.total ?? 0)} sub={llm?.errors ? `${llm.errors} erro(s)` : 'sem erros'} accent={T.violet} />
        <StatCard T={T} label="Auto-aprovação" value={fmtPct(llm?.auto_approve_rate ?? 0)} sub="das chamadas LLM" accent={T.green} />
        <StatCard T={T} label="Ações do Device" value={String(fast_path?.total ?? 0)} sub={`avg ${fast_path?.latency_mean_ms ?? 0}ms`} accent={T.cyan} />
        <StatCard T={T} label="API Health" value={fmtPct(api_health?.success_rate ?? 1)} sub={`${api_health?.total ?? 0} fetches`} accent={(api_health?.success_rate ?? 1) >= 0.95 ? T.green : T.rose} />
      </div>

      {/* LLM + Fast Path */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        {llm && (
          <Section T={T} title="LLM — Gemini">
            <div style={cardStyle}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10 }}>
                {[
                  { label: 'Latência média', value: `${llm.latency_mean_ms}ms` },
                  { label: 'p95', value: `${llm.latency_p95_ms}ms` },
                  { label: 'Gemini puro', value: `${llm.gemini_mean_ms}ms` },
                ].map(({ label, value }) => (
                  <div key={label} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                    <span style={{ fontSize: 10, color: T.t3 }}>{label}</span>
                    <span style={{ fontSize: 13, fontFamily: T.mono, fontWeight: 500, color: T.t1 }}>{value}</span>
                  </div>
                ))}
              </div>
              <div style={dividerStyle}>
                <span style={{ fontSize: 10, color: T.t3 }}>Tokens médios</span>
                <div style={{ display: 'flex', gap: 16 }}>
                  <span style={{ fontSize: 11, color: T.t2 }}>Entrada: <span style={{ fontFamily: T.mono, color: T.t1 }}>{llm.tokens_in_mean}</span></span>
                  <span style={{ fontSize: 11, color: T.t2 }}>Saída: <span style={{ fontFamily: T.mono, color: T.t1 }}>{llm.tokens_out_mean}</span></span>
                </div>
              </div>
              {llm.top_plugins.length > 0 && (
                <div style={dividerStyle}>
                  <span style={{ fontSize: 10, color: T.t3 }}>Plugins mais usados</span>
                  {llm.top_plugins.map(({ plugin, count }) => (
                    <BarRow key={plugin} T={T} label={plugin} value={count} max={maxPluginCount} unit="x" color={T.violet} />
                  ))}
                </div>
              )}
            </div>
          </Section>
        )}

        {fast_path && (
          <Section T={T} title="Fast Path — Device">
            <div style={cardStyle}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 10 }}>
                {[
                  { label: 'Latência média', value: `${fast_path.latency_mean_ms}ms` },
                  { label: 'p95', value: `${fast_path.latency_p95_ms}ms` },
                ].map(({ label, value }) => (
                  <div key={label} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                    <span style={{ fontSize: 10, color: T.t3 }}>{label}</span>
                    <span style={{ fontSize: 13, fontFamily: T.mono, fontWeight: 500, color: T.t1 }}>{value}</span>
                  </div>
                ))}
              </div>
              {fast_path.top_commands.length > 0 && (
                <div style={dividerStyle}>
                  <span style={{ fontSize: 10, color: T.t3 }}>Comandos mais usados</span>
                  {fast_path.top_commands.map(({ command, count }) => (
                    <BarRow key={command} T={T} label={command} value={count} max={maxCmdCount} unit="x" color={T.cyan} />
                  ))}
                </div>
              )}
              {tick && (
                <div style={dividerStyle}>
                  <span style={{ fontSize: 10, color: T.t3 }}>Tick loop ({tick.total} ciclos)</span>
                  <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                    <span style={{ fontSize: 11, color: T.t2 }}>avg <span style={{ fontFamily: T.mono, color: T.t1 }}>{tick.duration_mean_ms}ms</span></span>
                    <span style={{ fontSize: 11, color: T.t2 }}>p95 <span style={{ fontFamily: T.mono, color: T.t1 }}>{tick.duration_p95_ms}ms</span></span>
                    {tick.error_rate > 0 && (
                      <span style={{ fontSize: 11, color: T.rose }}>{fmtPct(tick.error_rate)} com erro</span>
                    )}
                  </div>
                </div>
              )}
            </div>
          </Section>
        )}
      </div>

      {/* API Health */}
      {api_health && api_health.by_domain.length > 0 && (
        <Section T={T} title="API Health — Serviços Externos">
          <div style={{ ...cardStyle, gap: 8 }}>
            <div style={{
              display: 'grid',
              gridTemplateColumns: '1fr 48px 48px 1fr',
              gap: 8,
              paddingBottom: 8,
              borderBottom: `1px solid ${T.border}`,
              fontSize: 10,
              color: T.t3,
            }}>
              <span>Domínio</span>
              <span style={{ textAlign: 'right' }}>OK</span>
              <span style={{ textAlign: 'right' }}>Falhas</span>
              <span style={{ textAlign: 'right' }}>Avg</span>
            </div>
            {api_health.by_domain.map(({ domain, ok, fail, avg_ms }) => (
              <div key={domain} style={{ display: 'grid', gridTemplateColumns: '1fr 48px 48px 1fr', gap: 8, alignItems: 'center' }}>
                <span style={{ fontSize: 11, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: T.t2 }}>{domain}</span>
                <span style={{ fontSize: 11, textAlign: 'right', fontFamily: T.mono, color: T.green }}>{ok}</span>
                <span style={{ fontSize: 11, textAlign: 'right', fontFamily: T.mono, color: fail > 0 ? T.rose : T.t3 }}>{fail}</span>
                <BarRow T={T} label="" value={avg_ms} max={maxDomainMs} unit="ms" color={T.cyan} />
              </div>
            ))}
          </div>
        </Section>
      )}

      {/* Recent events */}
      {recent_events && recent_events.length > 0 && (
        <Section T={T} title="Eventos Recentes">
          <div style={{ background: T.s1, border: `1px solid ${T.border}`, borderRadius: 10, overflow: 'hidden' }}>
            {recent_events.map((e, i) => {
              const type = e.type as string
              const ts = e.ts as string
              const rest = Object.entries(e)
                .filter(([k]) => k !== 'type' && k !== 'ts')
                .map(([k, v]) => `${k}=${typeof v === 'object' ? JSON.stringify(v) : v}`)
                .join('  ')
              return (
                <div
                  key={i}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 10,
                    padding: '8px 14px',
                    borderBottom: i < recent_events.length - 1 ? `1px solid ${T.border}` : undefined,
                    fontSize: 11,
                    fontFamily: T.mono,
                    color: T.t3,
                  }}
                >
                  <span style={{ flexShrink: 0, width: 76, textAlign: 'right' }}>{fmtTime(ts)}</span>
                  <EventBadge T={T} type={type} />
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: T.t2 }}>{rest}</span>
                </div>
              )
            })}
          </div>
        </Section>
      )}
    </div>
  )
}
