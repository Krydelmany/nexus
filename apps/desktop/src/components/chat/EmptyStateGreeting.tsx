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
    greeting: name => name ? `Boa madrugada, ${name}.` : 'Boa madrugada.',
  },
  {
    from: 6, to: 12, label: 'MANHÃ',
    greeting: name => name ? `Bom dia, ${name}.` : 'Bom dia.',
  },
  {
    from: 12, to: 18, label: 'TARDE',
    greeting: name => name ? `Boa tarde, ${name}.` : 'Boa tarde.',
  },
  {
    from: 18, to: 24, label: 'NOITE',
    greeting: name => name ? `Boa noite, ${name}.` : 'Boa noite.',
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

  return (
    <div className="empty-state-greeting" style={{
      flex: 1,
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      paddingBottom: 24,
    }}>

      {/* Marca + frase */}
      <div className="chat-greeting__brand" style={{
        display: 'flex',
        alignItems: 'center',
        gap: 14,
        minHeight: 64,
        marginBottom: 8,
        width: 'min(100%, 680px)',
        justifyContent: 'center',
      }}>
        {/* Discreto: a marca acompanha a saudação sem disputar com ela. */}
        <span className="chat-greeting__mark"><NexusLogo size={44} label="Nexus" /></span>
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

      <p className="chat-greeting__lead" style={{
        margin: '0 0 24px',
        color: T.t2,
        fontFamily: T.sans,
        fontSize: 'calc(14px * var(--ui-scale, 1))',
        lineHeight: 1.5,
        textAlign: 'center',
      }}>
        Comece por uma ação rápida ou descreva o que deseja no dispositivo.
      </p>

      <div aria-label="Ações rápidas" className="chat-greeting__actions">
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
            className="chat-quick"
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
