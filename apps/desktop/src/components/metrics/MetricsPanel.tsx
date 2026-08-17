import { useEffect, useState, useCallback, useRef } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import type { Theme } from '../../themes'
import { SERVER_URL } from '../../config'

const REFRESH_INTERVAL = 15_000

interface MetricsData {
  empty?: boolean
  period?: { first: string; last: string; event_count: number }
  llm?: {
    total: number; errors: number; auto_approve_rate: number
    risk_distribution?: { low: number; medium: number; high: number; critical: number }
    latency_mean_ms: number; latency_p95_ms: number; gemini_mean_ms: number
    tokens_in_mean: number; tokens_out_mean: number
    tool_count_mean?: number | null; instrumented_count?: number
    cohorts?: {
      model: string; prompt_version: string; total: number; errors: number
      tool_count_mean: number | null; instrumented_count: number
      tokens_in_mean: number; gemini_mean_ms: number; last_seen: string
    }[]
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

// ── Animação de contagem progressiva (rAF, eased) ───────────────────────────
function useCountUp(target: number, duration = 750): number {
  const [val, setVal] = useState(target)
  const valRef = useRef(target)
  useEffect(() => { valRef.current = val }, [val])
  useEffect(() => {
    const from = valRef.current
    if (from === target) return
    let raf = 0
    const start = performance.now()
    const tick = (now: number) => {
      const t = Math.min((now - start) / duration, 1)
      const eased = 1 - Math.pow(1 - t, 3) // easeOutCubic
      setVal(from + (target - from) * eased)
      if (t < 1) raf = requestAnimationFrame(tick)
      else setVal(target)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, duration])
  return val
}

function CountUp({ value, format }: { value: number; format: (n: number) => string }) {
  return <>{format(useCountUp(value))}</>
}

// ── Bloco de entrada com fade/slide escalonado ──────────────────────────────
function Reveal({ delay = 0, children, style }: { delay?: number; children: React.ReactNode; style?: React.CSSProperties }) {
  return (
    <div style={{ animation: `msgIn 460ms cubic-bezier(0.16,1,0.3,1) both`, animationDelay: `${delay}ms`, ...style }}>
      {children}
    </div>
  )
}

function StatCard({ label, value, format, sub, accent, T }: {
  label: string; value: number; format: (n: number) => string; sub?: string; accent: string; T: Theme
}) {
  return (
    <div className="widget-card" style={{
      background: T.s1,
      backgroundImage: `radial-gradient(circle at 100% 0%, ${accent}1f, transparent 62%)`,
      border: `1px solid ${T.border}`,
      borderRadius: 12,
      padding: '14px 16px',
      display: 'flex',
      flexDirection: 'column',
      gap: 5,
      position: 'relative',
      overflow: 'hidden',
    }}>
      <span style={{ position: 'absolute', top: 0, left: 0, width: 3, height: '100%', background: accent, opacity: 0.7 }} />
      <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3, letterSpacing: '0.06em', textTransform: 'uppercase' }}>{label}</span>
      <span style={{ fontSize: 'calc(23px * var(--ui-scale, 1))', fontWeight: 600, color: accent, fontFamily: T.sans, lineHeight: 1.1 }}>
        <CountUp value={value} format={format} />
      </span>
      {sub && <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3 }}>{sub}</span>}
    </div>
  )
}

function Section({ title, accent, children, T }: { title: string; accent?: string; children: React.ReactNode; T: Theme }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <h3 style={{
        fontSize: 'calc(10px * var(--ui-scale, 1))', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.12em',
        color: T.t3, margin: 0, display: 'flex', alignItems: 'center', gap: 7,
      }}>
        {accent && <span style={{ width: 5, height: 5, borderRadius: '50%', background: accent, boxShadow: `0 0 6px ${accent}` }} />}
        {title}
      </h3>
      {children}
    </div>
  )
}

// Barra horizontal: gradiente + glow + crescimento animado no mount.
function BarRow({ label, value, max, unit = 'ms', color, T }: {
  label: string; value: number; max: number; unit?: string; color: string; T: Theme
}) {
  const pct = max > 0 ? Math.min((value / max) * 100, 100) : 0
  const [w, setW] = useState(0)
  useEffect(() => {
    const raf = requestAnimationFrame(() => setW(pct))
    return () => cancelAnimationFrame(raf)
  }, [pct])
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
      <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', width: 140, flexShrink: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: T.t2 }}>{label}</span>
      <div style={{ flex: 1, height: 5, borderRadius: 3, background: T.s3, overflow: 'hidden' }}>
        <div style={{
          height: '100%', borderRadius: 3, width: `${w}%`,
          background: `linear-gradient(90deg, ${color}99, ${color})`,
          boxShadow: `0 0 8px ${color}55`,
          transition: 'width 700ms cubic-bezier(0.16,1,0.3,1)',
        }} />
      </div>
      <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', width: 56, textAlign: 'right', fontFamily: T.sans, color: T.t2 }}>{value}{unit}</span>
    </div>
  )
}

const RISK_LEVELS: { key: 'low' | 'medium' | 'high' | 'critical'; label: string; color: keyof Theme }[] = [
  { key: 'low', label: 'Low', color: 'green' },
  { key: 'medium', label: 'Medium', color: 'cyan' },
  { key: 'high', label: 'High', color: 'amber' },
  { key: 'critical', label: 'Critical', color: 'rose' },
]

// Distribuição de risco das ações do LLM (Risk Engine) — barra empilhada animada.
function RiskDistribution({ dist, T }: {
  dist: { low: number; medium: number; high: number; critical: number }; T: Theme
}) {
  const total = RISK_LEVELS.reduce((s, l) => s + (dist[l.key] || 0), 0)
  const [grown, setGrown] = useState(false)
  useEffect(() => { const r = requestAnimationFrame(() => setGrown(true)); return () => cancelAnimationFrame(r) }, [])
  return (
    <div style={{ borderTop: `1px solid ${T.border}`, paddingTop: 12, display: 'flex', flexDirection: 'column', gap: 9 }}>
      <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>Distribuição de risco · governança ({total} ações)</span>
      <div style={{ display: 'flex', height: 9, borderRadius: 5, overflow: 'hidden', background: T.s3 }}>
        {total > 0 && RISK_LEVELS.map(l => {
          const v = dist[l.key] || 0
          if (v === 0) return null
          const c = T[l.color] as string
          return (
            <div key={l.key} title={`${l.label}: ${v}`} style={{
              width: grown ? `${(v / total) * 100}%` : '0%',
              background: `linear-gradient(90deg, ${c}aa, ${c})`,
              boxShadow: `inset 0 0 6px ${c}55`,
              transition: 'width 800ms cubic-bezier(0.16,1,0.3,1)',
            }} />
          )
        })}
      </div>
      <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap' }}>
        {RISK_LEVELS.map(l => {
          const c = T[l.color] as string
          const v = dist[l.key] || 0
          return (
            <span key={l.key} style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 'calc(11px * var(--ui-scale, 1))', color: v > 0 ? T.t2 : T.t4 }}>
              <span style={{ width: 8, height: 8, borderRadius: 2, background: c, boxShadow: v > 0 ? `0 0 6px ${c}` : 'none', flexShrink: 0, opacity: v > 0 ? 1 : 0.4 }} />
              {l.label} <span style={{ fontFamily: T.sans, color: v > 0 ? T.t1 : T.t4 }}>{v}</span>
            </span>
          )
        })}
      </div>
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
      fontSize: 'calc(10px * var(--ui-scale, 1))', padding: '2px 6px', borderRadius: 4, fontFamily: T.sans,
      background: `${color}18`, color, border: `1px solid ${color}30`, flexShrink: 0,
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

const fmtInt = (n: number) => String(Math.round(n))
const fmtPctN = (n: number) => `${(n * 100).toFixed(1)}%`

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
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 9, color: T.t3 }}>
        <span style={{ width: 7, height: 7, borderRadius: '50%', background: T.violet2, boxShadow: `0 0 8px ${T.violet2}`, animation: 'pulseA 1.5s infinite' }} />
        <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))' }}>Carregando métricas...</span>
      </div>
    )
  }

  if (!data || data.empty) {
    return (
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 8, color: T.t3, animation: 'msgIn 400ms ease both' }}>
        <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))' }}>Nenhuma métrica ainda.</span>
        <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))' }}>Use o sistema normalmente — os dados aparecem aqui automaticamente.</span>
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
    borderRadius: 12,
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

  const gradientRule = { height: 1, background: `linear-gradient(90deg, transparent, ${T.border}, transparent)`, flexShrink: 0 }

  return (
    <div className="nexus-scroll" style={{ flex: 1, overflowY: 'auto', padding: 24, background: T.bg, display: 'flex', flexDirection: 'column', gap: 20, position: 'relative' }}>

      {/* Barra de progresso até o próximo refresh */}
      <div style={{ position: 'sticky', top: -24, marginTop: -24, marginLeft: -24, marginRight: -24, height: 2, background: 'transparent', zIndex: 5 }}>
        <div style={{
          height: '100%',
          width: `${(countdown / (REFRESH_INTERVAL / 1000)) * 100}%`,
          background: `linear-gradient(90deg, ${T.violet}, ${T.violet2})`,
          boxShadow: `0 0 8px ${T.violet2}`,
          transition: 'width 1s linear',
        }} />
      </div>

      {/* Header */}
      <Reveal style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 'calc(14px * var(--ui-scale, 1))', fontWeight: 600, color: T.t1, display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ width: 6, height: 6, borderRadius: '50%', background: T.green, boxShadow: `0 0 7px ${T.green}`, animation: 'pulseA 2s infinite' }} />
            Métricas do Sistema
          </h2>
          {period && (
            <p style={{ margin: '4px 0 0 14px', fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3 }}>
              {period.event_count} eventos · {fmtTime(period.first)} → {fmtTime(period.last)}
            </p>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t3, fontFamily: T.sans }}>{countdown}s</span>
          <button
            onClick={fetchMetrics}
            className="nav-btn"
            onMouseEnter={e => { e.currentTarget.style.borderColor = T.borderV; e.currentTarget.style.color = T.t1 }}
            onMouseLeave={e => { e.currentTarget.style.borderColor = T.border; e.currentTarget.style.color = T.t2 }}
            style={{
              padding: '5px 12px', borderRadius: 8, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 500,
              background: T.s2, color: T.t2, border: `1px solid ${T.border}`, cursor: 'pointer',
            }}
          >
            Atualizar agora
          </button>
        </div>
      </Reveal>

      {/* Summary cards */}
      <Reveal delay={50}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 10 }}>
          <StatCard T={T} label="Chamadas LLM" value={llm?.total ?? 0} format={fmtInt} sub={llm?.errors ? `${llm.errors} erro(s)` : 'sem erros'} accent={T.violet2} />
          <StatCard T={T} label="Auto-aprovação" value={llm?.auto_approve_rate ?? 0} format={fmtPctN} sub="das chamadas LLM" accent={T.green} />
          <StatCard T={T} label="Ações do Device" value={fast_path?.total ?? 0} format={fmtInt} sub={`avg ${fast_path?.latency_mean_ms ?? 0}ms`} accent={T.cyan} />
          <StatCard T={T} label="API Health" value={api_health?.success_rate ?? 1} format={fmtPctN} sub={`${api_health?.total ?? 0} fetches`} accent={(api_health?.success_rate ?? 1) >= 0.95 ? T.green : T.rose} />
        </div>
      </Reveal>

      {/* LLM + Fast Path */}
      <Reveal delay={110}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
          {llm && (
            <Section T={T} title="LLM — Gemini" accent={T.violet2}>
              <div className="widget-card" style={cardStyle}>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10 }}>
                  {[
                    { label: 'Latência média', value: `${llm.latency_mean_ms}ms` },
                    { label: 'p95', value: `${llm.latency_p95_ms}ms` },
                    { label: 'Gemini puro', value: `${llm.gemini_mean_ms}ms` },
                  ].map(({ label, value }) => (
                    <div key={label} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>{label}</span>
                      <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))', fontFamily: T.sans, fontWeight: 500, color: T.t1 }}>{value}</span>
                    </div>
                  ))}
                </div>
                <div style={dividerStyle}>
                  <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>Tokens médios</span>
                  <div style={{ display: 'flex', gap: 16 }}>
                    <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2 }}>Entrada: <span style={{ fontFamily: T.sans, color: T.t1 }}>{llm.tokens_in_mean}</span></span>
                    <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2 }}>Saída: <span style={{ fontFamily: T.sans, color: T.t1 }}>{llm.tokens_out_mean}</span></span>
                  </div>
                </div>
                {llm.tool_count_mean !== null && llm.tool_count_mean !== undefined && (
                  <div style={dividerStyle}>
                    <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>Contexto de ferramentas</span>
                    <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2 }}>
                      <span style={{ fontFamily: T.sans, color: T.t1 }}>{llm.tool_count_mean.toFixed(1)}</span> schemas por chamada
                      {' · '}{llm.instrumented_count ?? 0}/{llm.total} chamadas instrumentadas
                    </span>
                  </div>
                )}
                {llm.cohorts && llm.cohorts.length > 0 && (
                  <div style={dividerStyle}>
                    <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>Comparativo de modelo e prompt</span>
                    <div style={{
                      display: 'grid', gridTemplateColumns: 'minmax(120px, 1.6fr) 42px 62px 62px 70px', gap: 7,
                      fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3,
                    }}>
                      <span>Coorte</span><span style={{ textAlign: 'right' }}>Chamadas</span><span style={{ textAlign: 'right' }}>Schemas</span><span style={{ textAlign: 'right' }}>Tokens</span><span style={{ textAlign: 'right' }}>Gemini</span>
                      {llm.cohorts.map(cohort => (
                        <div key={`${cohort.model}-${cohort.prompt_version}`} style={{ display: 'contents' }}>
                          <span title={`Última chamada: ${cohort.last_seen}`} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: T.t2 }}>
                            {cohort.model} · v{cohort.prompt_version}
                          </span>
                          <span style={{ textAlign: 'right', fontFamily: T.sans, color: cohort.errors > 0 ? T.rose : T.t1 }}>
                            {cohort.total}{cohort.errors > 0 ? `/${cohort.errors} erro(s)` : ''}
                          </span>
                          <span title={`${cohort.instrumented_count}/${cohort.total} chamadas instrumentadas`} style={{ textAlign: 'right', fontFamily: T.sans, color: T.t1 }}>
                            {cohort.tool_count_mean === null ? '—' : cohort.tool_count_mean.toFixed(1)}
                          </span>
                          <span style={{ textAlign: 'right', fontFamily: T.sans, color: T.t1 }}>{cohort.tokens_in_mean}</span>
                          <span style={{ textAlign: 'right', fontFamily: T.sans, color: T.t1 }}>{cohort.gemini_mean_ms}ms</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                {llm.risk_distribution && <RiskDistribution T={T} dist={llm.risk_distribution} />}
                {llm.top_plugins.length > 0 && (
                  <div style={dividerStyle}>
                    <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>Plugins mais usados</span>
                    {llm.top_plugins.map(({ plugin, count }) => (
                      <BarRow key={plugin} T={T} label={plugin} value={count} max={maxPluginCount} unit="x" color={T.violet2} />
                    ))}
                  </div>
                )}
              </div>
            </Section>
          )}

          {fast_path && (
            <Section T={T} title="Fast Path — Device" accent={T.cyan}>
              <div className="widget-card" style={cardStyle}>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 10 }}>
                  {[
                    { label: 'Latência média', value: `${fast_path.latency_mean_ms}ms` },
                    { label: 'p95', value: `${fast_path.latency_p95_ms}ms` },
                  ].map(({ label, value }) => (
                    <div key={label} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>{label}</span>
                      <span style={{ fontSize: 'calc(13px * var(--ui-scale, 1))', fontFamily: T.sans, fontWeight: 500, color: T.t1 }}>{value}</span>
                    </div>
                  ))}
                </div>
                {fast_path.top_commands.length > 0 && (
                  <div style={dividerStyle}>
                    <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>Comandos mais usados</span>
                    {fast_path.top_commands.map(({ command, count }) => (
                      <BarRow key={command} T={T} label={command} value={count} max={maxCmdCount} unit="x" color={T.cyan} />
                    ))}
                  </div>
                )}
                {tick && (
                  <div style={dividerStyle}>
                    <span style={{ fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3 }}>Tick loop ({tick.total} ciclos)</span>
                    <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                      <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2 }}>avg <span style={{ fontFamily: T.sans, color: T.t1 }}>{tick.duration_mean_ms}ms</span></span>
                      <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.t2 }}>p95 <span style={{ fontFamily: T.sans, color: T.t1 }}>{tick.duration_p95_ms}ms</span></span>
                      {tick.error_rate > 0 && (
                        <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', color: T.rose }}>{fmtPctN(tick.error_rate)} com erro</span>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </Section>
          )}
        </div>
      </Reveal>

      {/* API Health */}
      {api_health && api_health.by_domain.length > 0 && (
        <Reveal delay={170}>
          <Section T={T} title="API Health — Serviços Externos" accent={T.cyan}>
            <div className="widget-card" style={{ ...cardStyle, gap: 8 }}>
              <div style={{
                display: 'grid', gridTemplateColumns: '1fr 48px 48px 1fr', gap: 8,
                paddingBottom: 8, borderBottom: `1px solid ${T.border}`, fontSize: 'calc(10px * var(--ui-scale, 1))', color: T.t3,
              }}>
                <span>Domínio</span>
                <span style={{ textAlign: 'right' }}>OK</span>
                <span style={{ textAlign: 'right' }}>Falhas</span>
                <span style={{ textAlign: 'right' }}>Avg</span>
              </div>
              {api_health.by_domain.map(({ domain, ok, fail, avg_ms }) => (
                <div key={domain} style={{ display: 'grid', gridTemplateColumns: '1fr 48px 48px 1fr', gap: 8, alignItems: 'center' }}>
                  <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: T.t2 }}>{domain}</span>
                  <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', textAlign: 'right', fontFamily: T.sans, color: T.green }}>{ok}</span>
                  <span style={{ fontSize: 'calc(11px * var(--ui-scale, 1))', textAlign: 'right', fontFamily: T.sans, color: fail > 0 ? T.rose : T.t3 }}>{fail}</span>
                  <BarRow T={T} label="" value={avg_ms} max={maxDomainMs} unit="ms" color={T.cyan} />
                </div>
              ))}
            </div>
          </Section>
        </Reveal>
      )}

      {/* Recent events */}
      {recent_events && recent_events.length > 0 && (
        <Reveal delay={230}>
          <Section T={T} title="Eventos Recentes" accent={T.amber}>
            <div style={{ background: T.s1, border: `1px solid ${T.border}`, borderRadius: 12, overflow: 'hidden' }}>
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
                      display: 'flex', alignItems: 'center', gap: 10, padding: '8px 14px',
                      borderBottom: i < recent_events.length - 1 ? `1px solid ${T.border}` : undefined,
                      fontSize: 'calc(11px * var(--ui-scale, 1))', fontFamily: T.sans, color: T.t3,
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
        </Reveal>
      )}

      <div style={gradientRule} />
    </div>
  )
}
