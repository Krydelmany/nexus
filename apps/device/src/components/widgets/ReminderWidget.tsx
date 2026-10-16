import type { ActionPayload, ReminderWidget as ReminderWidgetData } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { CalibrationRail, Nameplate, Readout } from './InstrumentParts'
import { S, getWidgetForm } from './widgetForm'

/**
 * ReminderWidget — lembrete recorrente NATIVO e funcional (hero widget de Educação +
 * Acessibilidade). Estados: 'done' (feito hoje), 'due' (chegou a hora — destaca),
 * 'upcoming' (aguardando). O botão dispara comandos REAIS (reminder.mark_done / reset)
 * que persistem no backend via button_press — diferente do HTML inerte.
 *
 * Responsivo: 1 linha vira faixa com horário + ação compacta; 2 linhas mantém o
 * formulário vertical; 3–4 linhas ganham a régua do dia (00→24h) com o horário
 * marcado — o espaço extra vira contexto temporal, não decoração.
 */
export function ReminderWidget({
  widget,
  onAction,
}: {
  widget: ReminderWidgetData
  onAction: (a: ActionPayload) => void
}) {
  const form = getWidgetForm(widget)
  const { title, time, done, due } = widget

  const accent = done ? 'var(--success)' : due ? 'var(--timer-orange)' : 'var(--accent)'
  const stateLabel = done ? 'Feito hoje' : due ? 'Hora de fazer' : `Agendado ${time}`

  // Posição no dia (00:00 → 23:59) para a régua de contexto
  const [hh, mm] = (time || '0:0').split(':').map(Number)
  const dayPct = Number.isFinite(hh) && Number.isFinite(mm)
    ? Math.max(0, Math.min(100, ((hh * 60 + mm) / 1440) * 100))
    : 0

  const markDone = () => onAction({ command: 'reminder.mark_done', args: { widget_state: widget } })
  const reset = () => onAction({ command: 'reminder.reset', args: { widget_state: widget } })

  const actionButton = (
    <button
      type="button"
      onClick={done ? reset : markDone}
      className="touchable"
      aria-label={done ? 'Desmarcar lembrete' : 'Marcar lembrete como feito'}
      style={{
        width: form.single ? 'auto' : '100%',
        minHeight: form.single ? S(34) : S(54),
        minWidth: form.single ? S(46) : undefined,
        borderRadius: 12,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: S(7),
        fontFamily: 'var(--font-sans)',
        fontWeight: 700,
        fontSize: S(form.single ? 12 : 15),
        letterSpacing: '0.01em',
        background: done ? 'transparent' : accent,
        // Laranja (atrasado) pede texto escuro; o azul do acento usa o token do modo.
        color: done ? 'var(--text-tertiary)' : due ? '#0c0c0e' : 'var(--on-accent, #0c0c0e)',
        border: done ? '1px solid var(--border)' : 'none',
        boxShadow: done ? 'none' : `0 4px 16px color-mix(in srgb, ${accent} 26%, transparent)`,
        flexShrink: 0,
        padding: `0 ${S(10)}`,
      }}
    >
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
        {done
          ? <path d="M3 10a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8M3 3v5h5" />
          : <path d="M20 6 9 17l-5-5" />}
      </svg>
      {!form.single && (done ? 'Desmarcar' : 'Marcar como feito')}
    </button>
  )

  return (
    <div
      className="widget-card h-full"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: form.single ? 6 : 8,
        padding: form.single ? '8px 12px' : form.roomy ? '16px 18px 14px' : 16,
        background: 'var(--surface-1)',
        // due grita pela borda + textos/ação coloridos — nunca pela cor de fundo
        border: `1px solid color-mix(in srgb, ${accent} ${due ? 45 : 14}%, transparent)`,
        transition: 'border-color 300ms ease',
      }}
    >
      <Nameplate
        label={widgetTitle('reminder', title)}
        meta={stateLabel}
        metaColor={accent}
      />

      {form.single ? (
        // 1 linha: horário + ação inline (sem empilhar — altura física é 100px)
        <div className="flex-1 flex items-center" style={{ gap: S(10), minWidth: 0 }}>
          <Readout
            value={time}
            valueSize={form.narrow ? 26 : 30}
            scale="content"
            title={`Horário ${time}`}
          />
          <div style={{ flex: 1 }} />
          {actionButton}
        </div>
      ) : (
        <>
          <div className="flex-1 flex items-center" style={{ gap: S(10), minWidth: 0 }}>
            <Readout
              value={time}
              valueSize={form.roomy ? 54 : 40}
              scale="primary"
              title={`Horário ${time}`}
            />
            <span
              style={{
                flex: 1,
                textAlign: 'right',
                fontFamily: 'var(--font-sans)',
                fontSize: S(11),
                color: 'var(--text-disabled)',
                lineHeight: 1.3,
                minWidth: 0,
              }}
            >
              {done ? 'Volta amanhã' : due ? 'Toque para concluir' : 'Aguardando o horário'}
            </span>
          </div>

          {form.roomy && (
            <div style={{ flexShrink: 0 }}>
              <CalibrationRail
                value={dayPct}
                accent={accent}
                height={6}
                divisions={24}
                majorEvery={6}
                className={due ? 'rail-cursor-live' : undefined}
              />
              <div
                className="flex items-center justify-between"
                style={{
                  marginTop: 4,
                  fontFamily: 'var(--font-mono)',
                  fontSize: S(8.5),
                  color: 'var(--text-disabled)',
                  letterSpacing: '0.06em',
                }}
              >
                <span>00h</span>
                <span>06h</span>
                <span>12h</span>
                <span>18h</span>
                <span>24h</span>
              </div>
            </div>
          )}

          {actionButton}
        </>
      )}
    </div>
  )
}
