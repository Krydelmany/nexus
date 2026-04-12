import { useEffect, useState, useCallback } from 'react'

const SERVER_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://localhost:8000'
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
  layout_full?: {
    required_total: number
    resolved_total: number
    accepted_total: number
    accepted_rate: number
    strategy_counts: Record<string, number>
  }
  recent_events?: Record<string, unknown>[]
}

function StatCard({ label, value, sub, accent }: {
  label: string; value: string; sub?: string; accent?: string
}) {
  return (
    <div className="rounded-xl p-4 flex flex-col gap-1" style={{ background: 'var(--surface-1)', border: '1px solid var(--border)' }}>
      <span className="text-xs" style={{ color: 'var(--text-tertiary)' }}>{label}</span>
      <span className="text-2xl font-semibold" style={{ color: accent || 'var(--text-primary)' }}>{value}</span>
      {sub && <span className="text-xs" style={{ color: 'var(--text-tertiary)' }}>{sub}</span>}
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-xs font-semibold uppercase tracking-widest" style={{ color: 'var(--text-tertiary)' }}>{title}</h3>
      {children}
    </div>
  )
}

function BarRow({ label, value, max, unit = 'ms', color }: {
  label: string; value: number; max: number; unit?: string; color?: string
}) {
  const pct = max > 0 ? Math.min((value / max) * 100, 100) : 0
  return (
    <div className="flex items-center gap-3">
      <span className="text-xs w-36 truncate shrink-0" style={{ color: 'var(--text-secondary)' }}>{label}</span>
      <div className="flex-1 h-1.5 rounded-full" style={{ background: 'var(--surface-3)' }}>
        <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: color || 'var(--accent)' }} />
      </div>
      <span className="text-xs w-16 text-right font-mono" style={{ color: 'var(--text-secondary)' }}>{value}{unit}</span>
    </div>
  )
}

function EventBadge({ type }: { type: string }) {
  const colors: Record<string, string> = {
    llm_call: 'var(--accent)',
    user_action: 'var(--success)',
    tick_cycle: 'var(--text-tertiary)',
    api_health: 'var(--stat-cyan)',
    layout_applied: 'var(--timer-orange)',
    layout_change: 'var(--cpu-blue)',
    layout_full_decision: 'var(--timer-orange)',
  }
  return (
    <span className="text-[10px] px-1.5 py-0.5 rounded font-mono" style={{
      background: `${colors[type] || 'var(--surface-3)'}22`,
      color: colors[type] || 'var(--text-tertiary)',
      border: `1px solid ${colors[type] || 'var(--border)'}44`,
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

  // Countdown visual
  useEffect(() => {
    const t = setInterval(() => setCountdown(c => Math.max(0, c - 1)), 1000)
    return () => clearInterval(t)
  }, [lastRefresh])

  if (loading) {
    return (
      <div className="flex-1 flex items-center justify-center" style={{ color: 'var(--text-tertiary)' }}>
        <span className="text-sm">Carregando métricas...</span>
      </div>
    )
  }

  if (!data || data.empty) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center gap-3" style={{ color: 'var(--text-tertiary)' }}>
        <span className="text-sm">Nenhuma métrica ainda.</span>
        <span className="text-xs">Use o sistema normalmente — os dados aparecem aqui automaticamente.</span>
      </div>
    )
  }

  const { llm, fast_path, tick, api_health, layout_full, recent_events, period } = data

  const maxPluginCount = Math.max(...(llm?.top_plugins.map(p => p.count) ?? [1]))
  const maxCmdCount = Math.max(...(fast_path?.top_commands.map(c => c.count) ?? [1]))
  const maxDomainMs = Math.max(...(api_health?.by_domain.map(d => d.avg_ms) ?? [1]))

  return (
    <div className="flex-1 overflow-y-auto p-6" style={{ background: 'var(--bg)' }}>
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-base font-semibold" style={{ color: 'var(--text-primary)' }}>Métricas do Sistema</h2>
          {period && (
            <p className="text-xs mt-0.5" style={{ color: 'var(--text-tertiary)' }}>
              {period.event_count} eventos · {fmtTime(period.first)} → {fmtTime(period.last)}
            </p>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs" style={{ color: 'var(--text-tertiary)' }}>
            Atualiza em {countdown}s
          </span>
          <button
            onClick={fetchMetrics}
            className="px-3 py-1.5 rounded-lg text-xs font-medium transition-colors"
            style={{ background: 'var(--surface-2)', color: 'var(--text-secondary)', border: '1px solid var(--border)' }}
          >
            Atualizar agora
          </button>
        </div>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-4 gap-3 mb-6">
        <StatCard
          label="Chamadas LLM"
          value={String(llm?.total ?? 0)}
          sub={llm?.errors ? `${llm.errors} erro(s)` : 'sem erros'}
          accent="var(--accent)"
        />
        <StatCard
          label="Auto-aprovação"
          value={fmtPct(llm?.auto_approve_rate ?? 0)}
          sub="das chamadas LLM"
          accent="var(--success)"
        />
        <StatCard
          label="Ações do Device"
          value={String(fast_path?.total ?? 0)}
          sub={`avg ${fast_path?.latency_mean_ms ?? 0}ms`}
          accent="var(--stat-cyan)"
        />
        <StatCard
          label="API Health"
          value={fmtPct(api_health?.success_rate ?? 1)}
          sub={`${api_health?.total ?? 0} fetches`}
          accent={(api_health?.success_rate ?? 1) >= 0.95 ? 'var(--success)' : 'var(--error)'}
        />
      </div>

      <div className="grid grid-cols-2 gap-6 mb-6">
        {/* LLM */}
        {llm && (
          <Section title="LLM — Gemini">
            <div className="rounded-xl p-4 flex flex-col gap-4" style={{ background: 'var(--surface-1)', border: '1px solid var(--border)' }}>
              <div className="grid grid-cols-3 gap-3">
                {[
                  { label: 'Latência média', value: `${llm.latency_mean_ms}ms` },
                  { label: 'p95', value: `${llm.latency_p95_ms}ms` },
                  { label: 'Gemini puro', value: `${llm.gemini_mean_ms}ms` },
                ].map(({ label, value }) => (
                  <div key={label} className="flex flex-col gap-0.5">
                    <span className="text-[10px]" style={{ color: 'var(--text-tertiary)' }}>{label}</span>
                    <span className="text-sm font-mono font-medium" style={{ color: 'var(--text-primary)' }}>{value}</span>
                  </div>
                ))}
              </div>
              <div className="flex flex-col gap-1.5 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
                <span className="text-[10px] mb-1" style={{ color: 'var(--text-tertiary)' }}>Tokens médios</span>
                <div className="flex gap-4">
                  <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>Entrada: <span className="font-mono" style={{ color: 'var(--text-primary)' }}>{llm.tokens_in_mean}</span></span>
                  <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>Saída: <span className="font-mono" style={{ color: 'var(--text-primary)' }}>{llm.tokens_out_mean}</span></span>
                </div>
              </div>
              {llm.top_plugins.length > 0 && (
                <div className="flex flex-col gap-2 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
                  <span className="text-[10px]" style={{ color: 'var(--text-tertiary)' }}>Plugins mais usados</span>
                  {llm.top_plugins.map(({ plugin, count }) => (
                    <BarRow key={plugin} label={plugin} value={count} max={maxPluginCount} unit="x" color="var(--accent)" />
                  ))}
                </div>
              )}
            </div>
          </Section>
        )}

        {/* Fast Path */}
        {fast_path && (
          <Section title="Fast Path — Device">
            <div className="rounded-xl p-4 flex flex-col gap-4" style={{ background: 'var(--surface-1)', border: '1px solid var(--border)' }}>
              <div className="grid grid-cols-2 gap-3">
                {[
                  { label: 'Latência média', value: `${fast_path.latency_mean_ms}ms` },
                  { label: 'p95', value: `${fast_path.latency_p95_ms}ms` },
                ].map(({ label, value }) => (
                  <div key={label} className="flex flex-col gap-0.5">
                    <span className="text-[10px]" style={{ color: 'var(--text-tertiary)' }}>{label}</span>
                    <span className="text-sm font-mono font-medium" style={{ color: 'var(--text-primary)' }}>{value}</span>
                  </div>
                ))}
              </div>
              {fast_path.top_commands.length > 0 && (
                <div className="flex flex-col gap-2 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
                  <span className="text-[10px]" style={{ color: 'var(--text-tertiary)' }}>Comandos mais usados</span>
                  {fast_path.top_commands.map(({ command, count }) => (
                    <BarRow key={command} label={command} value={count} max={maxCmdCount} unit="x" color="var(--stat-cyan)" />
                  ))}
                </div>
              )}
              {tick && (
                <div className="flex flex-col gap-2 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
                  <span className="text-[10px]" style={{ color: 'var(--text-tertiary)' }}>Tick loop ({tick.total} ciclos)</span>
                  <div className="flex gap-4">
                    <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>avg <span className="font-mono" style={{ color: 'var(--text-primary)' }}>{tick.duration_mean_ms}ms</span></span>
                    <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>p95 <span className="font-mono" style={{ color: 'var(--text-primary)' }}>{tick.duration_p95_ms}ms</span></span>
                    {tick.error_rate > 0 && (
                      <span className="text-xs" style={{ color: 'var(--error)' }}>{fmtPct(tick.error_rate)} com erro</span>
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
        <div className="mb-6">
          <Section title="API Health — Serviços Externos">
            <div className="rounded-xl p-4 flex flex-col gap-2" style={{ background: 'var(--surface-1)', border: '1px solid var(--border)' }}>
              <div className="grid grid-cols-4 gap-2 pb-2 text-[10px]" style={{ color: 'var(--text-tertiary)', borderBottom: '1px solid var(--border)' }}>
                <span>Domínio</span><span className="text-right">OK</span><span className="text-right">Falhas</span><span className="text-right">Avg</span>
              </div>
              {api_health.by_domain.map(({ domain, ok, fail, avg_ms }) => (
                <div key={domain} className="grid grid-cols-4 gap-2 items-center">
                  <span className="text-xs truncate" style={{ color: 'var(--text-secondary)' }}>{domain}</span>
                  <span className="text-xs text-right font-mono" style={{ color: 'var(--success)' }}>{ok}</span>
                  <span className="text-xs text-right font-mono" style={{ color: fail > 0 ? 'var(--error)' : 'var(--text-tertiary)' }}>{fail}</span>
                  <BarRow label="" value={avg_ms} max={maxDomainMs} unit="ms" color="var(--stat-cyan)" />
                </div>
              ))}
            </div>
          </Section>
        </div>
      )}

      {/* Layout cheio */}
      {layout_full && layout_full.required_total > 0 && (
        <div className="mb-6">
          <Section title="Layout Cheio — Decisões do Usuário">
            <div className="rounded-xl p-4 flex flex-col gap-2" style={{ background: 'var(--surface-1)', border: '1px solid var(--border)' }}>
              <div className="flex gap-4 text-xs" style={{ color: 'var(--text-secondary)' }}>
                <span>Solicitações: <span className="font-mono" style={{ color: 'var(--text-primary)' }}>{layout_full.required_total}</span></span>
                <span>Resolvidas: <span className="font-mono" style={{ color: 'var(--text-primary)' }}>{layout_full.resolved_total}</span></span>
                <span>Aceitas: <span className="font-mono" style={{ color: 'var(--text-primary)' }}>{layout_full.accepted_total}</span></span>
                <span>Taxa de aceite: <span className="font-mono" style={{ color: 'var(--text-primary)' }}>{fmtPct(layout_full.accepted_rate)}</span></span>
              </div>
            </div>
          </Section>
        </div>
      )}

      {/* Recent events */}
      {recent_events && recent_events.length > 0 && (
        <Section title="Eventos Recentes">
          <div className="rounded-xl overflow-hidden" style={{ background: 'var(--surface-1)', border: '1px solid var(--border)' }}>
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
                  className="flex items-start gap-3 px-4 py-2.5 text-xs font-mono"
                  style={{
                    borderBottom: i < recent_events.length - 1 ? '1px solid var(--border)' : undefined,
                    color: 'var(--text-tertiary)',
                  }}
                >
                  <span className="shrink-0 w-20 text-right">{fmtTime(ts)}</span>
                  <EventBadge type={type} />
                  <span className="truncate" style={{ color: 'var(--text-secondary)' }}>{rest}</span>
                </div>
              )
            })}
          </div>
        </Section>
      )}
    </div>
  )
}
