import type { CSSProperties, ReactNode } from 'react'
import { useEffect, useState } from 'react'
import type { NavPage, UserProfile } from '../../types/desktop'
import { useTheme } from '../../contexts/ThemeContext'
import { ProfileBadge } from '../profile/ProfileBadge'
import './sidebar.css'

interface SidebarProps {
  active: NavPage
  setActive: (page: NavPage) => void
  activeProfile: UserProfile | null
  onOpenProfile: () => void
  /** Nexus Core socket state. */
  connected?: boolean
}

interface NavItem {
  label: string
  page: NavPage
  icon: ReactNode
}

/*
 * One icon family: 24-unit grid, 1.75 stroke, round joins, outline only.
 * The single filled detail is the Nexus core diamond inside the Assistente
 * bubble — the same diamond that sits at the centre of the brand mark.
 *
 * Each icon has a small gesture on hover (classes nav-anim-*, sidebar.css):
 * the spark turns, tiles pop, bars grow, the plug plugs in, the ? wobbles,
 * the list is written, the sliders slide.
 */
const NAV_ITEMS: NavItem[] = [
  {
    label: 'Assistente',
    page: 'dashboard',
    icon: (
      <>
        {/* Four-point spark: the assistant's gesture, with the Nexus core diamond at its centre. */}
        <path className="nav-anim-spin" d="M12 2.8c.7 5.2 3.9 8.4 9.2 9.2-5.3.8-8.5 4-9.2 9.2-.7-5.2-3.9-8.4-9.2-9.2 5.3-.8 8.5-4 9.2-9.2Z" />
        <path d="M12 9.9l2.1 2.1-2.1 2.1-2.1-2.1Z" fill="currentColor" stroke="none" />
      </>
    ),
  },
  {
    label: 'Widgets',
    page: 'widgets',
    icon: (
      <>
        {/* Bento layout, like the device grid the studio arranges. */}
        <rect className="nav-anim-tile" x="3" y="3.5" width="8" height="17" rx="2.2" />
        <rect className="nav-anim-tile" x="13" y="3.5" width="8" height="7" rx="2.2" />
        <rect className="nav-anim-tile" x="13" y="13.5" width="8" height="7" rx="2.2" />
      </>
    ),
  },
  {
    label: 'Métricas',
    page: 'metrics',
    icon: (
      <>
        <path d="M3.5 20.5h17" />
        <path className="nav-anim-bar" d="M7 17v-5" />
        <path className="nav-anim-bar" d="M12 17V5.5" />
        <path className="nav-anim-bar" d="M17 17V9" />
      </>
    ),
  },
  {
    label: 'Plugins',
    page: 'plugins',
    icon: (
      <>
        <g className="nav-anim-plug">
          <path d="M9 3v4M15 3v4" />
          <path d="M6.5 7h11v3a5.5 5.5 0 0 1-11 0V7Z" />
        </g>
        <path d="M12 15.5V21" />
      </>
    ),
  },
]

const FOOTER_ITEMS: NavItem[] = [
  {
    label: 'Suporte',
    page: 'support',
    icon: (
      <>
        <circle cx="12" cy="12" r="9" />
        <g className="nav-anim-wobble">
          <path d="M9.6 9.4a2.5 2.5 0 0 1 4.8 1c0 1.6-2.4 2.1-2.4 3.4" />
          <path d="M12 17h.01" />
        </g>
      </>
    ),
  },
  {
    label: 'Atividade',
    page: 'logs',
    icon: (
      <>
        <path className="nav-anim-line" d="M9 6h11" pathLength={1} />
        <path className="nav-anim-line" d="M9 12h11" pathLength={1} />
        <path className="nav-anim-line" d="M9 18h7" pathLength={1} />
        <path d="M4.5 6h.01M4.5 12h.01M4.5 18h.01" />
      </>
    ),
  },
]

const SETTINGS_ICON = (
  <>
    {/* Trilhos inteiros com um vão (dasharray) no lugar do botão: no hover o
        vão anda junto com o botão, sem quebrar o desenho. */}
    <path className="nav-anim-track nav-anim-track--a" d="M4 7h16" strokeDasharray="9 4 16" />
    <path className="nav-anim-track nav-anim-track--b" d="M4 17h16" strokeDasharray="3 4 16" />
    <circle className="nav-anim-knob nav-anim-knob--a" cx="15" cy="7" r="2" />
    <circle className="nav-anim-knob nav-anim-knob--b" cx="9" cy="17" r="2" />
  </>
)

function NavIcon({ children, size = 18 }: { children: ReactNode; size?: number }) {
  return (
    <svg
      className="nexus-sidebar__icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  )
}

function NavButton({ item, active, collapsed, onNavigate }: {
  item: NavItem
  active: NavPage
  collapsed: boolean
  onNavigate: (page: NavPage) => void
}) {
  const isActive = active === item.page

  return (
    <button
      aria-label={item.label}
      aria-current={isActive ? 'page' : undefined}
      title={collapsed ? item.label : undefined}
      onClick={() => onNavigate(item.page)}
      className="nexus-sidebar__item tactile-btn"
    >
      <NavIcon>{item.icon}</NavIcon>
      {/* Sempre montado: recolher só desbota o texto. Montar/desmontar fazia os
          rótulos sumirem num corte seco enquanto a largura ainda animava. */}
      <span className="nexus-sidebar__label" aria-hidden={collapsed || undefined}>{item.label}</span>
    </button>
  )
}

/*
 * Connection is never announced with a badge. The mark itself carries it:
 * full colour when the Core answers, softly faded while it is away, and one
 * gentle turn when it comes back. Screen readers get the same facts in words.
 */
const LINK_LABEL = {
  online: 'Nexus conectado',
  offline: 'Reconectando ao Nexus Core',
} as const

export function Sidebar({
  active,
  setActive,
  activeProfile,
  onOpenProfile,
  connected = false,
}: SidebarProps) {
  const { T, themeKey } = useTheme()
  const [collapsed, setCollapsed] = useState(false)

  const link = connected ? 'online' : 'offline'

  // Derived-state pattern: compare against the previous value during render.
  const [previousLink, setPreviousLink] = useState(link)
  const [arriving, setArriving] = useState(false)
  if (previousLink !== link) {
    setPreviousLink(link)
    setArriving(previousLink === 'offline' && link === 'online')
  }
  useEffect(() => {
    if (!arriving) return
    const timer = window.setTimeout(() => setArriving(false), 1300)
    return () => window.clearTimeout(timer)
  }, [arriving])

  const vars = {
    '--sb-bg': T.s1,
    '--sb-border': T.border,
    '--sb-hover': T.s3,
    '--sb-active-bg': T.violetG,
    '--sb-active-border': T.borderV,
    '--sb-accent': T.violet2,
    '--sb-t1': T.t1,
    '--sb-t2': T.t2,
    '--sb-t3': T.t3,
    '--sb-t4': T.t4,
    '--sb-font': T.sans,
    '--sb-mono': T.mono,
  } as CSSProperties

  return (
    <div
      role="navigation"
      aria-label="Navegação principal"
      className={`nexus-sidebar nexus-sidebar--${link}${collapsed ? ' nexus-sidebar--collapsed' : ''}`}
      data-tone={themeKey.startsWith('light') ? 'light' : 'dark'}
      style={vars}
    >
      {/* Marca: só o logotipo — o símbolo já aparece no chat, no device e nas prévias.
          Minúsculas arredondadas como as fitas; o x é o cruzamento delas, por isso só ele
          leva a cor do símbolo (nos temas Mono, a do texto). Recolhida, fica o x sozinho.
          O logotipo também carrega o estado: esmaece enquanto o Core está fora.
          Recolhida, a marca desbota e fica só o botão de expandir, na mesma linha:
          a altura do topo não muda e a navegação não salta. */}
      <div className="nexus-sidebar__brand">
        <span
          className={`nexus-sidebar__name nexus-wordmark${arriving ? ' nexus-wordmark--arriving' : ''}`}
          role="img"
          aria-label="Nexus"
        >
          <span aria-hidden="true">ne<span className="nexus-wordmark__x">x</span>us</span>
        </span>
        <span className="nexus-sidebar__sr" role="status">{LINK_LABEL[link]}</span>

        <button
          className="nexus-sidebar__collapse tactile-btn"
          onClick={() => setCollapsed(c => !c)}
          aria-label={collapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'}
          aria-expanded={!collapsed}
          title={collapsed ? 'Expandir menu' : 'Recolher menu'}
        >
          <NavIcon size={16}>
            <rect x="3" y="4" width="18" height="16" rx="3" />
            <path d="M9.5 4v16" />
            {collapsed
              ? <path className="nav-anim-nudge nav-anim-nudge--right" d="M13.5 10l2 2-2 2" />
              : <path className="nav-anim-nudge nav-anim-nudge--left" d="M16 10l-2 2 2 2" />}
          </NavIcon>
        </button>
      </div>

      <div className="nexus-sidebar__nav">
        {NAV_ITEMS.map(item => (
          <NavButton key={item.page} item={item} active={active} collapsed={collapsed} onNavigate={setActive} />
        ))}
      </div>

      <div className="nexus-sidebar__footer">
        {FOOTER_ITEMS.map(item => (
          <NavButton key={item.page} item={item} active={active} collapsed={collapsed} onNavigate={setActive} />
        ))}

        <div className="nexus-sidebar__account">
          <div style={{ flex: 1, minWidth: 0 }}>
            <ProfileBadge
              className="tactile-btn"
              activeProfile={activeProfile}
              collapsed={collapsed}
              onClick={onOpenProfile}
            />
          </div>
          {/* Os dois botões de configurações ficam montados e trocam por transição
              (largura aqui, altura abaixo); `inert` tira o escondido do foco e do leitor. */}
          <button
            className="nexus-sidebar__settings tactile-btn"
            onClick={() => setActive('settings')}
            title="Configurações"
            aria-label="Abrir configurações"
            aria-current={active === 'settings' ? 'page' : undefined}
            inert={collapsed}
          >
            <NavIcon>{SETTINGS_ICON}</NavIcon>
          </button>
        </div>
        <button
          className="nexus-sidebar__item nexus-sidebar__item--collapsed-only tactile-btn"
          onClick={() => setActive('settings')}
          title="Configurações"
          aria-label="Abrir configurações"
          aria-current={active === 'settings' ? 'page' : undefined}
          inert={!collapsed}
        >
          <NavIcon>{SETTINGS_ICON}</NavIcon>
        </button>
      </div>
    </div>
  )
}
