import { useState } from 'react'
import type {
  ActionPackageAction,
  ActionPackageSnapshot,
  ActionPanelWidget as ActionPanelWidgetData,
} from 'shared-types'
import { widgetTitle } from 'shared-types'
import { useActionPackages } from '../../hooks/actionPackages'
import { Nameplate, Readout } from './InstrumentParts'
import { S, getWidgetForm } from './widgetForm'

/**
 * ActionPanelWidget — botões de um plugin + o LED desenhado na tela.
 *
 * O LED da tela espelha `circuit.led_on`, que é o que o HOST escreveu no pino
 * (e o adaptador confirmou), nunca o que o plugin diz de si mesmo. Sem LED
 * físico ligado (`kind: 'fake'`), o desenho mostra o que o LED real faria.
 */

const FAULT_TEXT: Record<string, string> = {
  'capability-denied': 'pediu uma peça que não tem permissão',
  'invalid-arguments': 'tentou usar o LED de um jeito não permitido',
  'invalid-state': 'devolveu um valor fora do combinado',
  'invalid-result': 'respondeu num formato errado',
  'too-many-requests': 'mexeu no LED vezes demais',
  'plugin-crashed': 'travou',
  'plugin-timeout': 'demorou demais para responder',
  'plugin-reported-error': 'avisou que o LED não confirmou',
  'led-unconfirmed': 'o LED não confirmou',
  'led-on-too-long': 'deixou o LED aceso tempo demais',
  'led-flashing-too-fast': 'piscou o LED rápido demais',
  'package-source-rejected': 'tem código proibido',
  'output-limit': 'mandou dados demais',
  'protocol-violation': 'quebrou o protocolo',
}

function formatSeconds(total: number): string {
  const safe = Math.max(0, Math.floor(total))
  const m = Math.floor(safe / 60)
  const s = safe % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

function describeLed(snapshot: ActionPackageSnapshot): string {
  if (snapshot.fault) return `Bloqueado: o plugin ${FAULT_TEXT[snapshot.fault] ?? snapshot.fault}. LED apagado por segurança.`
  // Um LED só: sem ele, o plugin não roda até alguém passar o LED na tela de Plugins.
  if (snapshot.owns_led === false) return 'O LED está com outro plugin. Passe para este na tela de Plugins.'
  if (snapshot.listens_to?.includes('media')) {
    return `${snapshot.circuit.led_on ? 'LED aceso' : 'LED apagado'}. Este plugin segue o widget de Mídia.`
  }
  const { state } = snapshot
  if (state.active === true) return 'LED aceso: você está em foco.'
  if (typeof state.blinks_left === 'number' && state.blinks_left > 0) return 'Tempo acabou: o LED está piscando.'
  return 'LED apagado. Aperte para começar.'
}

/** LED de 5 mm visto de frente: cúpula, base e duas pernas. */
function LedGlyph({ on, size }: { on: boolean | null; size: number }) {
  const lit = on === true
  const unknown = on === null
  const body = lit ? 'var(--timer-orange)' : unknown ? 'var(--text-disabled)' : 'var(--surface-3, #2a2a30)'
  return (
    <svg
      viewBox="0 0 40 60"
      role="img"
      aria-label={lit ? 'LED aceso' : unknown ? 'LED sem confirmação' : 'LED apagado'}
      style={{
        width: S(size),
        height: S(size * 1.5),
        flexShrink: 0,
        overflow: 'visible',
        filter: lit ? 'drop-shadow(0 0 10px var(--timer-orange)) drop-shadow(0 0 22px var(--timer-orange))' : 'none',
        transition: 'filter 120ms ease-out',
      }}
    >
      <path
        d="M8 30V16a12 12 0 0 1 24 0v14z"
        fill={body}
        stroke="rgba(255,255,255,0.18)"
        strokeWidth="1.2"
        style={{ transition: 'fill 120ms ease-out' }}
      />
      {lit && <ellipse cx="15" cy="15" rx="3.5" ry="6" fill="rgba(255,255,255,0.55)" />}
      <rect x="5" y="30" width="30" height="5" rx="1.5" fill={body} stroke="rgba(255,255,255,0.18)" strokeWidth="1.2" />
      <line x1="15" y1="35" x2="15" y2="58" stroke="var(--text-tertiary)" strokeWidth="2" strokeLinecap="round" />
      <line x1="25" y1="35" x2="25" y2="52" stroke="var(--text-tertiary)" strokeWidth="2" strokeLinecap="round" />
      {unknown && (
        <text x="20" y="25" textAnchor="middle" fontSize="14" fontWeight="700" fill="var(--surface-1)">?</text>
      )}
    </svg>
  )
}

export function ActionPanelWidget({ widget }: { widget: ActionPanelWidgetData }) {
  const form = getWidgetForm(widget)
  const { packages, press, reset } = useActionPackages()
  const snapshot = packages[widget.plugin_id]
  const [minutes, setMinutes] = useState<number | null>(null)

  const card = (children: React.ReactNode) => (
    <div
      className="widget-card h-full"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: form.single ? 4 : 8,
        padding: form.single ? '8px 12px' : 14,
        background: 'var(--surface-1)',
        border: '1px solid rgba(255,255,255,0.07)',
      }}
    >
      {children}
    </div>
  )

  if (!snapshot) {
    return card(
      <span style={{ margin: 'auto', fontSize: S(12), color: 'var(--text-tertiary)' }}>
        Plugin indisponível
      </span>,
    )
  }

  const { circuit, state, fault } = snapshot
  const withoutLed = snapshot.owns_led === false
  const timeField = Object.keys(state).find(name => name.endsWith('_s') && typeof state[name] === 'number')
  const startAction = snapshot.actions.find(action => action.params.some(param => param.type === 'integer'))
  const minuteParam = startAction?.params.find(param => param.type === 'integer')
  const chosenMinutes = minutes ?? (minuteParam?.type === 'integer' ? minuteParam.default : 0)

  const paramsFor = (action: ActionPackageAction): Record<string, number | boolean> =>
    action === startAction && minuteParam ? { [minuteParam.name]: chosenMinutes } : {}

  const stepMinutes = (delta: number) => {
    if (minuteParam?.type !== 'integer') return
    setMinutes(Math.min(minuteParam.max, Math.max(minuteParam.min, chosenMinutes + delta)))
  }

  const smallButton = (label: string, onClick: () => void, disabled = false) => (
    <button
      type="button"
      className="touchable"
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      style={{
        width: S(30),
        height: S(30),
        borderRadius: 10,
        border: '1px solid var(--border)',
        background: 'var(--surface-2)',
        color: 'var(--text-secondary)',
        fontWeight: 700,
        fontSize: S(15),
        opacity: disabled ? 0.4 : 1,
      }}
    >
      {label}
    </button>
  )

  const active = state.active === true
  const primaryReadout = timeField
    ? formatSeconds(active ? Number(state[timeField]) : chosenMinutes * 60)
    : circuit.led_on ? 'Aceso' : 'Apagado'

  return card(
    <>
      <Nameplate
        label={widgetTitle('action_panel', widget.label)}
        meta={[
          circuit.kind === 'gpio' ? `LED real · pino ${circuit.board_pin}` : `Simulado · pino ${circuit.board_pin}`,
          // Só aparece depois que uma pessoa aprovou o código escrito pela IA.
          snapshot.origin?.author === 'llm' ? 'código da IA' : null,
          withoutLed ? 'sem o LED' : null,
        ].filter(Boolean).join(' · ')}
        metaColor={fault ? 'var(--danger, #f87171)' : 'var(--text-tertiary)'}
      />

      <div className="flex-1 flex items-center" style={{ gap: S(16), minHeight: 0 }}>
        <LedGlyph on={circuit.led_on} size={form.single ? 22 : 40} />
        <div className="flex flex-col" style={{ gap: S(4), minWidth: 0, flex: 1 }}>
          <div className="flex items-center" style={{ gap: S(8) }}>
            <Readout value={primaryReadout} valueSize={form.single ? 30 : 46} scale="primary" />
            {!active && !fault && !withoutLed && minuteParam && (
              <div className="flex" style={{ gap: S(6) }}>
                {smallButton('−', () => stepMinutes(-5), chosenMinutes <= (minuteParam.type === 'integer' ? minuteParam.min : 0))}
                {smallButton('+', () => stepMinutes(5), chosenMinutes >= (minuteParam.type === 'integer' ? minuteParam.max : 0))}
              </div>
            )}
          </div>
          {!form.single && (
            <span style={{ fontSize: S(11), lineHeight: 1.3, color: fault ? 'var(--danger, #f87171)' : 'var(--text-secondary)' }}>
              {describeLed(snapshot)}
            </span>
          )}
        </div>
      </div>

      <div className="flex" style={{ gap: S(8), flexShrink: 0 }}>
        {fault ? (
          <ActionButton label="Reiniciar plugin" primary onClick={() => reset(widget.plugin_id)} />
        ) : withoutLed ? null : (
          snapshot.actions.map(action => {
            const isStart = action === startAction
            return (
              <ActionButton
                key={action.action_id}
                label={action.label}
                primary={isStart ? !active : active}
                onClick={() => press(widget.plugin_id, action.action_id, paramsFor(action))}
              />
            )
          })
        )}
      </div>
    </>,
  )
}

function ActionButton({ label, primary, onClick }: { label: string; primary: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      className="touchable"
      aria-label={label}
      onClick={onClick}
      style={{
        flex: 1,
        minHeight: S(40),
        borderRadius: 12,
        border: primary ? 'none' : '1px solid var(--border)',
        background: primary ? 'var(--accent)' : 'var(--surface-2)',
        color: primary ? 'var(--on-accent, #0c0c0e)' : 'var(--text-secondary)',
        fontFamily: 'var(--font-sans)',
        fontWeight: 700,
        fontSize: S(12.5),
        letterSpacing: '0.02em',
      }}
    >
      {label}
    </button>
  )
}
