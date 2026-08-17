import type { ActionPayload, ReminderWidget as ReminderWidgetData } from 'shared-types'

/**
 * ReminderWidget — lembrete recorrente NATIVO e funcional (hero widget de Educação +
 * Acessibilidade). Estados: 'done' (feito hoje), 'due' (chegou a hora — destaca),
 * 'upcoming' (aguardando). O botão dispara comandos REAIS (reminder.mark_done / reset)
 * que persistem no backend via button_press — diferente do HTML inerte.
 *
 * Fontes/alvos multiplicam por var(--ui-scale) para a adaptação por perfil (P1.1):
 * quando o perfil ativo for low-vision/idoso, o device sobe --ui-scale e tudo cresce.
 */
const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`

export function ReminderWidget({
  widget,
  onAction,
}: {
  widget: ReminderWidgetData
  onAction: (a: ActionPayload) => void
}) {
  const { title, time, done, due } = widget

  const accent = done ? 'var(--success)' : due ? 'var(--timer-orange)' : 'var(--stat-cyan)'
  const stateLabel = done ? '✓ Feito hoje' : due ? 'HORA DE FAZER' : `Agendado · ${time}`

  const markDone = () => onAction({ command: 'reminder.mark_done', args: { widget_state: widget } })
  const reset = () => onAction({ command: 'reminder.reset', args: { widget_state: widget } })

  return (
    <div
      className="widget-card h-full"
      style={{
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        padding: 16,
        background: 'var(--surface-1)',
        // due grita pela borda + textos/botão coloridos — nunca pela cor de fundo
        border: `1px solid color-mix(in srgb, ${accent} ${due ? 45 : 14}%, transparent)`,
        transition: 'border-color 300ms ease',
      }}
    >
      {/* Título + estado */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, minWidth: 0 }}>
        <span
          style={{
            fontFamily: 'var(--font-sans)',
            fontWeight: 700,
            color: 'var(--text-primary)',
            fontSize: P(22),
            lineHeight: 1.1,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
          }}
        >
          {title}
        </span>
        <span
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: S(14),
            letterSpacing: '0.06em',
            textTransform: 'uppercase',
            color: accent,
            fontWeight: 600,
          }}
        >
          {stateLabel}
        </span>
      </div>

      {/* Ação — alvo de toque grande (acessibilidade) */}
      <button
        onClick={done ? reset : markDone}
        className="touchable"
        style={{
          width: '100%',
          minHeight: 54,
          marginTop: 12,
          borderRadius: 12,
          fontFamily: 'var(--font-sans)',
          fontWeight: 700,
          fontSize: S(15),
          letterSpacing: '0.01em',
          background: done ? 'transparent' : accent,
          color: done ? 'var(--text-tertiary)' : '#0c0c0e',
          border: done ? '1px solid var(--border)' : 'none',
          boxShadow: done ? 'none' : `0 4px 16px color-mix(in srgb, ${accent} 28%, transparent)`,
        }}
      >
        {done ? 'Desmarcar' : 'Marcar como feito'}
      </button>
    </div>
  )
}
