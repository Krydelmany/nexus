import { useState, useEffect, useMemo } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { NexusLogo } from '../shared/NexusLogo'
import type { QuickAction, QuickActionResult } from '../../types/desktop'

/**
 * EmptyStateGreeting — a tela viva do chat vazio.
 *
 * - Saudação estável por período do dia ao lado da marca Nexus.
 * - Relógio real como eyebrow — o horário é o dado que dirige a tela.
 * - Três ações nativas prontas para adicionar ao dispositivo.
 */

interface Props {
  name: string
  onQuickAction: (action: QuickAction, label: string) => Promise<QuickActionResult>
  disabled?: boolean
}

type Period = { label: string; greeting: (name: string) => string }

// A tela limpa é um lugar de repouso. A saudação muda com o período do dia,
// mas permanece estável durante a sessão para não virar um carrossel.
const PERIODS: Array<{ from: number; to: number } & Period> = [
  {
    from: 0, to: 6, label: 'MADRUGADA',
    greeting: name => `Boa madrugada, ${name}.`,
  },
  {
    from: 6, to: 12, label: 'MANHÃ',
    greeting: name => `Bom dia, ${name}.`,
  },
  {
    from: 12, to: 18, label: 'TARDE',
    greeting: name => `Boa tarde, ${name}.`,
  },
  {
    from: 18, to: 24, label: 'NOITE',
    greeting: name => `Boa noite, ${name}.`,
  },
]

const QUICK_ACTIONS: Array<{ label: string; action: QuickAction }> = [
  { label: 'Pomodoro', action: { namespace: 'pomodoro', action: 'create', args: {} } },
  { label: 'Clima em São Paulo', action: { namespace: 'weather', action: 'get', args: { city: 'São Paulo' } } },
  { label: 'Monitor do sistema', action: { namespace: 'system_stats', action: 'get', args: {} } },
]

function useClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(t)
  }, [])
  return now
}

export function EmptyStateGreeting({ name, onQuickAction, disabled = false }: Props) {
  const { T } = useTheme()
  const now = useClock()
  const [loadingAction, setLoadingAction] = useState<string | null>(null)

  const period = useMemo(() => {
    const hour = now.getHours()
    return PERIODS.find(p => hour >= p.from && hour < p.to) ?? PERIODS[3]
  }, [now])

  const greeting = period.greeting(name)

  const clock = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

  return (
    <div className="empty-state-greeting" style={{
      flex: 1,
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      paddingBottom: 24,
    }}>

      {/* Eyebrow — relógio real, o dado que dirige a tela */}
      <div style={{
        fontFamily: T.sans,
        fontSize: 'calc(12px * var(--ui-scale, 1))',
        color: T.t3,
        letterSpacing: '0.22em',
        marginBottom: 16,
        display: 'flex',
        alignItems: 'center',
        gap: 8,
      }}>

        {clock} · {period.label}
      </div>

      {/* Marca + frase */}
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: 20,
        minHeight: 64,
        marginBottom: 8,
        width: 'min(100%, 680px)',
        justifyContent: 'center',
      }}>
        <NexusLogo size={48} label="Nexus" />
        <h1
          style={{
            fontFamily: T.sans,
            fontSize: 'calc(32px * var(--ui-scale, 1))',
            fontWeight: 400,
            color: T.t1,
            letterSpacing: '-0.02em',
            margin: 0,
            maxWidth: 560,
            textAlign: 'left',
            lineHeight: 1.15,
          }}
        >
          {greeting}
        </h1>
      </div>

      <p style={{
        margin: '0 0 24px',
        color: T.t2,
        fontFamily: T.sans,
        fontSize: 'calc(14px * var(--ui-scale, 1))',
        lineHeight: 1.5,
        textAlign: 'center',
      }}>
        Comece por uma ação rápida ou descreva o que deseja no dispositivo.
      </p>

      <div aria-label="Ações rápidas" style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'center' }}>
        {QUICK_ACTIONS.map(({ label, action }) => {
          const isLoading = loadingAction === label
          const isUnavailable = disabled || loadingAction !== null
          return (
            <button
            key={label}
            type="button"
            data-quick-action={`${action.namespace}.${action.action}`}
            aria-busy={isLoading || undefined}
            disabled={isUnavailable}
            onClick={() => {
              if (isUnavailable) return
              setLoadingAction(label)
              void onQuickAction(action, label).finally(() => setLoadingAction(null))
            }}
            style={{
              borderRadius: 999,
              border: `1px solid ${T.border}`,
              background: 'transparent',
              color: isUnavailable ? T.t3 : T.t2,
              padding: '8px 13px',
              fontFamily: T.sans,
              fontSize: 'calc(13px * var(--ui-scale, 1))',
              cursor: isUnavailable ? 'not-allowed' : 'pointer',
              transition: 'color 0.16s ease, border-color 0.16s ease, background 0.16s ease',
            }}
            onMouseEnter={event => {
              if (!isUnavailable) {
                event.currentTarget.style.color = T.t1
                event.currentTarget.style.borderColor = T.borderV
                event.currentTarget.style.background = T.s2
              }
            }}
            onMouseLeave={event => {
              event.currentTarget.style.color = isUnavailable ? T.t3 : T.t2
              event.currentTarget.style.borderColor = T.border
              event.currentTarget.style.background = 'transparent'
            }}
          >
            {isLoading && <span className="quick-action-spinner" aria-hidden="true" />}
            {isLoading && action.namespace === 'weather' ? 'Buscando clima…' : label}
          </button>
          )
        })}
      </div>
    </div>
  )
}
