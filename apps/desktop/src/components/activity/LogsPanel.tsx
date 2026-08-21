import type { OperationLogEntry } from '../../types/desktop'
import { useTheme } from '../../contexts/ThemeContext'

interface LogsPanelProps {
  entries: OperationLogEntry[]
  onClear: () => void
}

const OPERATION_LABELS: Record<string, string> = {
  add_widget: 'Widget adicionado',
  update_widget: 'Widget atualizado',
  remove_widget: 'Widget removido',
  reorder_widget: 'Layout reorganizado',
}

function formatTimestamp(timestamp: string) {
  const date = new Date(timestamp)
  return Number.isNaN(date.getTime()) ? 'Horário indisponível' : date.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

export function LogsPanel({ entries, onClear }: LogsPanelProps) {
  const { T } = useTheme()
  const visibleEntries = [...entries].reverse()

  return (
    <main style={{ flex: 1, overflow: 'auto', padding: '48px clamp(28px, 6vw, 96px)', color: T.t1 }}>
      <div style={{ maxWidth: 760 }}>
        <div style={{ display: 'flex', alignItems: 'start', justifyContent: 'space-between', gap: 20 }}>
          <div>
            <span style={{ color: T.violet2, fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))', fontWeight: 700, letterSpacing: '0.12em' }}>ATIVIDADE</span>
            <h1 style={{ margin: '10px 0 8px', fontFamily: T.sans, fontSize: 'calc(30px * var(--ui-scale, 1))', letterSpacing: '-0.03em' }}>Logs da sessão</h1>
            <p style={{ margin: 0, color: T.t2, fontFamily: T.sans, fontSize: 'calc(14px * var(--ui-scale, 1))' }}>Ações aplicadas ao painel nesta sessão.</p>
          </div>
          {entries.length > 0 && <button type="button" onClick={onClear} className="tactile-btn" style={{ padding: '8px 11px', borderRadius: 8, border: `1px solid ${T.border}`, background: 'transparent', color: T.t3, fontFamily: T.sans, cursor: 'pointer' }}>Limpar</button>}
        </div>

        <section style={{ marginTop: 30, border: `1px solid ${T.border}`, borderRadius: 14, overflow: 'hidden', background: T.s1 }}>
          {visibleEntries.length === 0 ? (
            <div style={{ padding: '40px 22px', textAlign: 'center', fontFamily: T.sans }}>
              <div style={{ color: T.t2, fontSize: 'calc(15px * var(--ui-scale, 1))' }}>Nenhuma ação registrada ainda.</div>
              <p style={{ margin: '8px 0 0', color: T.t4, fontSize: 'calc(13px * var(--ui-scale, 1))' }}>Crie, edite ou remova um widget para acompanhar a atividade aqui.</p>
            </div>
          ) : visibleEntries.map((entry, index) => (
            <article key={`${entry.timestamp}-${index}`} style={{ display: 'flex', gap: 14, padding: '15px 18px', borderBottom: index === visibleEntries.length - 1 ? 'none' : `1px solid ${T.border}` }}>
              <span style={{ marginTop: 5, width: 7, height: 7, flexShrink: 0, borderRadius: '50%', background: T.violet2, boxShadow: `0 0 7px ${T.violet2}` }} />
              <div style={{ minWidth: 0 }}>
                <strong style={{ display: 'block', fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', fontWeight: 600 }}>{OPERATION_LABELS[entry.operation] ?? entry.operation}</strong>
                <span style={{ display: 'block', marginTop: 3, color: T.t2, fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))' }}>{entry.summary}</span>
                <time dateTime={entry.timestamp} style={{ display: 'block', marginTop: 5, color: T.t4, fontFamily: T.sans, fontSize: 'calc(11px * var(--ui-scale, 1))' }}>{formatTimestamp(entry.timestamp)}</time>
              </div>
            </article>
          ))}
        </section>
      </div>
    </main>
  )
}
