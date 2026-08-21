import React, { useState, useEffect, useMemo } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import { ConstellationLogo } from './ConstellationLogo'
import type { ConstellationShape } from './ConstellationLogo'

/**
 * EmptyStateGreeting — a tela viva do chat vazio.
 *
 * - Saudação por período do dia, ciclando frases; a cada troca, os dots da
 *   ConstellationLogo viajam entre a forma NEXUS e o glifo da frase.
 * - Relógio real como eyebrow — o horário é o dado que dirige a tela.
 * - Categorias estilo Claude: pill abre um dropdown de prompts reais do Nexus;
 *   clicar envia direto no chat (nada de encher o input).
 */

interface Props {
  name: string
  onSendPrompt: (text: string) => void
}

type Phrase = { text: string; shape: ConstellationShape }
type Period = { label: string; phrases: (name: string) => Phrase[] }

// Frases no domínio do sistema (painel, widgets, timers, música, clima) —
// nada de papo de dev. Sempre alternando nexus ↔ glifo pra logo ficar viva.
const PERIODS: Array<{ from: number; to: number } & Period> = [
  {
    from: 0, to: 6, label: 'MADRUGADA',
    phrases: name => [
      { text: `Boa madrugada, ${name}.`, shape: 'nexus' },
      { text: 'Está tudo quieto por aqui.', shape: 'moon' },
      { text: 'Quer deixar algo pronto para amanhã?', shape: 'nexus' },
      { text: 'Posso montar um widget para você.', shape: 'bulb' },
      { text: 'Vamos organizar o painel?', shape: 'nexus' },
      { text: 'Quando quiser, eu estou por aqui.', shape: 'moon' },
    ],
  },
  {
    from: 6, to: 12, label: 'MANHÃ',
    phrases: name => [
      { text: `Bom dia, ${name}.`, shape: 'nexus' },
      { text: 'Por onde você quer começar?', shape: 'sun' },
      { text: 'Posso ajudar a organizar seu painel.', shape: 'nexus' },
      { text: 'Clima, timer ou música? É só pedir.', shape: 'note' },
      { text: 'O que você quer montar hoje?', shape: 'bulb' },
      { text: 'Vamos preparar o dia?', shape: 'sun' },
    ],
  },
  {
    from: 12, to: 18, label: 'TARDE',
    phrases: name => [
      { text: `Boa tarde, ${name}.`, shape: 'nexus' },
      { text: 'Como está indo por aí?', shape: 'chart' },
      { text: 'Quer ajustar alguma coisa no painel?', shape: 'nexus' },
      { text: 'Se precisar, posso criar um widget novo.', shape: 'bulb' },
      { text: 'Quer iniciar um pomodoro?', shape: 'nexus' },
      { text: 'Vamos seguir com o que falta?', shape: 'chart' },
    ],
  },
  {
    from: 18, to: 24, label: 'NOITE',
    phrases: name => [
      { text: `Boa noite, ${name}.`, shape: 'nexus' },
      { text: 'Vamos encerrar o dia com calma?', shape: 'moon' },
      { text: 'Ainda dá tempo de organizar alguma coisa.', shape: 'nexus' },
      { text: 'Quer colocar uma música para tocar?', shape: 'note' },
      { text: 'Posso deixar o painel pronto para amanhã.', shape: 'nexus' },
      { text: 'Quando precisar, é só chamar.', shape: 'moon' },
    ],
  },
]

// --- Ícones das categorias (lucide-style, stroke 2) ---

const ic = (paths: React.ReactNode, size = 15) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    {paths}
  </svg>
)

const CATEGORY_ICONS = {
  media: ic(<><path d="M9 18V5l12-2v13" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="16" r="3" /></>),
  produtividade: ic(<><circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" /></>),
  monitoramento: ic(<path d="M22 12h-4l-3 9L9 3l-3 9H2" />),
  criativo: ic(<path d="M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z" />),
}

type CategoryKey = keyof typeof CATEGORY_ICONS

const CATEGORIES: Array<{ key: CategoryKey; label: string; prompts: string[] }> = [
  {
    key: 'media', label: 'Mídia',
    prompts: [
      'Crie um controle de mídia',
      'Monta um deck com play/pause, próxima e volume',
      'Aplica uma skin estilo retrô no player de mídia',
    ],
  },
  {
    key: 'produtividade', label: 'Produtividade',
    prompts: [
      'Um pomodoro para meus estudos',
      'Um timer de 10 minutos pro chá',
      'Lembrete diário: beber água às 15h',
    ],
  },
  {
    key: 'monitoramento', label: 'Monitoramento',
    prompts: [
      'Monitor de CPU e RAM do sistema',
      'Cotação do dólar agora',
      'Preço do Bitcoin em tempo real',
      'Temperatura em São Paulo',
    ],
  },
  {
    key: 'criativo', label: 'Criativo',
    prompts: [
      'Um relógio analógico minimalista',
      'Widget com uma frase motivacional que muda a cada hora',
      'Contador regressivo pro fim de semana',
    ],
  },
]

const SPRING = 'cubic-bezier(0.16, 1, 0.3, 1)'

function useClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(t)
  }, [])
  return now
}

export function EmptyStateGreeting({ name, onSendPrompt }: Props) {
  const { T, themeKey } = useTheme()
  const now = useClock()
  const [phraseIdx, setPhraseIdx] = useState(0)
  const [mounted, setMounted] = useState(false)
  const [openCat, setOpenCat] = useState<CategoryKey | null>(null)

  const period = useMemo(() => {
    const hour = now.getHours()
    return PERIODS.find(p => hour >= p.from && hour < p.to) ?? PERIODS[3]
  }, [now])

  const phrases = useMemo(() => period.phrases(name), [period, name])
  const phrase = phrases[phraseIdx % phrases.length]

  useEffect(() => {
    const mountTimer = setTimeout(() => setMounted(true), 50)
    const interval = setInterval(() => setPhraseIdx(i => i + 1), 11_000)
    return () => {
      clearTimeout(mountTimer)
      clearInterval(interval)
    }
  }, [])

  const clock = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  const isDark = themeKey.startsWith('dark')
  const activeCategory = CATEGORIES.find(c => c.key === openCat)

  // Mantém o conteúdo do dropdown montado durante o fechamento — se desmontasse
  // no mesmo frame em que a track começa a encolher (grid-template-rows 1fr→0fr),
  // ela perde a altura de referência e o colapso vira instantâneo em vez de animado.
  // Some de verdade só quando a transição CSS termina (onTransitionEnd abaixo).
  // Ajuste feito direto no corpo do render (padrão recomendado pelo React pra
  // "estado derivado de uma prop/state que mudou"), não em useEffect.
  const [renderedCategory, setRenderedCategory] = useState<typeof CATEGORIES[number] | null>(null)
  if (activeCategory && activeCategory !== renderedCategory) {
    setRenderedCategory(activeCategory)
  }

  return (
    <div style={{
      flex: 1,
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      opacity: mounted ? 1 : 0,
      transition: 'opacity 0.8s ease-out',
      paddingBottom: 60,
    }}>

      {/* Eyebrow — relógio real, o dado que dirige a tela */}
      <div style={{
        fontFamily: T.sans,
        fontSize: 'calc(10px * var(--ui-scale, 1))',
        color: T.t4,
        letterSpacing: '0.22em',
        marginBottom: 26,
        display: 'flex',
        alignItems: 'center',
        gap: 8,
      }}>

        {clock} · {period.label}
      </div>

      {/* Constelação + frase */}
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: 20,
        height: 56,
        marginBottom: 44,
      }}>
        <ConstellationLogo shape={phrase.shape} size={46} color={T.cyan} />
        <h1
          key={phraseIdx}
          style={{
            fontFamily: T.sans,
            fontSize: 'calc(32px * var(--ui-scale, 1))',
            fontWeight: 400,
            color: T.t1,
            letterSpacing: '-0.02em',
            margin: 0,
            whiteSpace: 'nowrap',
            animation: `msgInSpring 0.9s ${SPRING} both`,
          }}
        >
          {phrase.text}
        </h1>
      </div>

      {/* Pills de categoria (estilo Claude) */}
      <div style={{
        display: 'flex',
        gap: 8,
        opacity: mounted ? 1 : 0,
        transform: mounted ? 'translateY(0)' : 'translateY(16px)',
        transition: `all 0.8s ${SPRING} 0.25s`,
      }}>
        {CATEGORIES.map(cat => {
          const active = openCat === cat.key
          return (
            <button
              key={cat.key}
              className="tactile-btn"
              onClick={() => setOpenCat(active ? null : cat.key)}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 7,
                padding: '9px 16px',
                borderRadius: 999,
                background: active
                  ? (isDark ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.05)')
                  : (isDark ? 'rgba(255,255,255,0.02)' : 'rgba(0,0,0,0.02)'),
                // As categorias precisam continuar distinguíveis antes do hover.
                // borderV mantém contraste suficiente em temas claros e escuros.
                border: `1px solid ${active ? `${T.cyan}40` : T.borderV}`,
                color: active ? T.t1 : T.t2,
                fontFamily: T.sans,
                fontSize: 'calc(12.5px * var(--ui-scale, 1))',
                fontWeight: 500,
                cursor: 'pointer',
                transition: `all 0.25s ${SPRING}`,
              }}
              onMouseEnter={e => { if (!active) { e.currentTarget.style.color = T.t1; e.currentTarget.style.borderColor = T.borderV } }}
              onMouseLeave={e => { if (!active) { e.currentTarget.style.color = T.t2; e.currentTarget.style.borderColor = T.borderV } }}
            >
              <span style={{ display: 'flex', color: active ? T.cyan : 'inherit', transition: 'color 0.25s' }}>
                {CATEGORY_ICONS[cat.key]}
              </span>
              {cat.label}
              <svg
                width="11" height="11" viewBox="0 0 24 24" fill="none"
                stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"
                style={{ transform: active ? 'rotate(180deg)' : 'none', transition: `transform 0.3s ${SPRING}`, opacity: 0.75 }}
              >
                <path d="M6 9l6 6 6-6" />
              </svg>
            </button>
          )
        })}
      </div>

      {/* Dropdown de prompts — um por vez, altura animada (abrir E fechar) */}
      <div
        style={{
          display: 'grid',
          gridTemplateRows: activeCategory ? '1fr' : '0fr',
          transition: `grid-template-rows 0.45s ${SPRING}`,
          width: '100%',
          maxWidth: 480,
        }}
        onTransitionEnd={() => { if (!activeCategory) setRenderedCategory(null) }}
      >
        <div style={{ overflow: 'hidden' }}>
          {renderedCategory && (
            <div key={renderedCategory.key} style={{ padding: '14px 4px 4px', display: 'flex', flexDirection: 'column', gap: 2 }}>
              {renderedCategory.prompts.map((p, i) => (
                <button
                  key={p}
                  onClick={() => onSendPrompt(p)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 12,
                    padding: '11px 14px',
                    borderRadius: 10,
                    background: 'transparent',
                    border: 'none',
                    color: T.t2,
                    fontFamily: T.sans,
                    fontSize: 'calc(13px * var(--ui-scale, 1))',
                    textAlign: 'left',
                    cursor: 'pointer',
                    transition: 'all 0.15s ease',
                    animation: `msgInSpring 0.45s ${SPRING} both`,
                    animationDelay: `${i * 0.05}s`,
                  }}
                  onMouseEnter={e => {
                    e.currentTarget.style.background = isDark ? 'rgba(255,255,255,0.04)' : 'rgba(0,0,0,0.04)'
                    e.currentTarget.style.color = T.t1
                    ;(e.currentTarget.lastChild as HTMLElement).style.opacity = '1'
                    ;(e.currentTarget.lastChild as HTMLElement).style.transform = 'translateX(0)'
                  }}
                  onMouseLeave={e => {
                    e.currentTarget.style.background = 'transparent'
                    e.currentTarget.style.color = T.t2
                    ;(e.currentTarget.lastChild as HTMLElement).style.opacity = '0'
                    ;(e.currentTarget.lastChild as HTMLElement).style.transform = 'translateX(-4px)'
                  }}
                >
                  {p}
                  <span style={{
                    display: 'flex',
                    color: T.cyan,
                    opacity: 0,
                    transform: 'translateX(-4px)',
                    transition: `all 0.2s ${SPRING}`,
                    flexShrink: 0,
                  }}>
                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                      <line x1="5" y1="12" x2="19" y2="12" />
                      <polyline points="12 5 19 12 12 19" />
                    </svg>
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
