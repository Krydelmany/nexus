import { useState } from 'react'
import type { NavPage, UserProfile } from '../../types/desktop'
import { useTheme } from '../../contexts/ThemeContext'
import { THEMES } from '../../themes'
import type { Theme, ThemeKey } from '../../themes'
import { NexusLogo } from '../shared/NexusLogo'
import { ProfileBadge } from '../profile/ProfileBadge'

interface SidebarProps {
  active: NavPage
  setActive: (page: NavPage) => void
  connected: boolean
  activeProfile: UserProfile | null
  onOpenProfile: () => void
}

interface NavItem {
  id: string
  icon: React.ReactNode
  page?: NavPage
  disabled?: boolean
}

const NAV_ITEMS: NavItem[] = [
  {
    id: 'Assistente',
    page: 'dashboard',
    icon: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <rect x="14" y="14" width="7" height="7" rx="1.5" />
      </>
    ),
  },
  {
    id: 'Widgets',
    page: 'widgets',
    icon: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <path d="M17.5 14v7M14 17.5h7" />
      </>
    ),
  },
  {
    id: 'Skins',
    page: 'skins',
    icon: (
      <>
        <polygon points="12 2 2 7 12 12 22 7 12 2" />
        <polyline points="2 17 12 22 22 17" />
        <polyline points="2 12 12 17 22 12" />
      </>
    ),
  },
  {
    id: 'Métricas',
    page: 'metrics',
    icon: (
      <>
        <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
      </>
    ),
  },
  {
    id: 'Dispositivo',
    disabled: true,
    icon: (
      <>
        <rect x="2" y="4" width="20" height="14" rx="2" />
        <path d="M8 20h8M12 18v2" />
      </>
    ),
  },
  {
    id: 'Plugins',
    disabled: true,
    icon: (
      <>
        <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z" />
      </>
    ),
  },
  {
    id: 'Console',
    disabled: true,
    icon: (
      <>
        <polyline points="4 17 10 11 4 5" />
        <line x1="12" y1="19" x2="20" y2="19" />
      </>
    ),
  },
]

function ThemeButton({ themeKey: currentKey, themeId, theme, collapsed, onClick }: {
  themeKey: string
  themeId: ThemeKey
  theme: Theme
  collapsed: boolean
  onClick: () => void
}) {
  const { T } = useTheme()
  const [hovered, setHovered] = useState(false)
  const on = currentKey === themeId
  return (
    <button
      className="tactile-btn"
      onClick={onClick}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      style={{
        flex: 1,
        padding: collapsed ? '10px 0' : '6px 0',
        borderRadius: 7,
        background: on ? T.violetG : hovered ? T.s4 : T.s3,
        border: `1px solid ${on ? T.borderV : T.border}`,
        cursor: 'pointer',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 4,
        transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
        transform: hovered && !on ? 'translateY(-1px)' : 'none',
      }}
    >
      <div style={{
        width: 14,
        height: 14,
        borderRadius: '50%',
        background: themeId.startsWith('dark')
          ? `linear-gradient(135deg, #242423 40%, ${theme.violet2})`
          : `linear-gradient(135deg, #FAF9F5 40%, ${theme.violet2})`,
        border: themeId.startsWith('light') ? '1px solid #D8D6D2' : '1px solid #444442',
        boxShadow: on ? `0 0 8px ${theme.violet2}` : hovered ? `0 0 4px ${theme.violet2}44` : 'none',
        transition: 'box-shadow 0.2s',
      }} />
      {!collapsed && (
        <span style={{
          fontFamily: T.mono,
          fontSize: 9,
          color: on ? T.violet2 : hovered ? T.t3 : T.t4,
          letterSpacing: '0.05em',
          transition: 'color 0.2s',
        }}>
          {theme.name}
        </span>
      )}
    </button>
  )
}

interface NavButtonProps {
  item: NavItem
  active: NavPage
  collapsed: boolean
  onNavigate: (page: NavPage) => void
}

function NavButton({ item, active, collapsed, onNavigate }: NavButtonProps) {
  const { T } = useTheme()
  const [hovered, setHovered] = useState(false)
  const isActive = item.page !== undefined && active === item.page

  return (
    <button
      onClick={() => !item.disabled && item.page && onNavigate(item.page)}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className="nav-btn tactile-btn"
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 9,
        padding: '9px 10px',
        borderRadius: 8,
        justifyContent: collapsed ? 'center' : 'flex-start',
        background: isActive ? T.violetG : hovered && !item.disabled ? 'rgba(255,255,255,0.06)' : 'transparent',
        border: `1px solid ${isActive ? T.borderV : 'transparent'}`,
        color: isActive ? T.t1 : item.disabled ? T.t4 : hovered ? T.t1 : T.t3,
        cursor: item.disabled ? 'not-allowed' : 'pointer',
        width: '100%',
        textAlign: 'left',
        position: 'relative',
        opacity: item.disabled ? 0.5 : 1,
        transition: 'all 0.2s',
      }}
    >
      <svg
        width="15" height="15"
        viewBox="0 0 24 24"
        fill="none"
        stroke={isActive ? T.violet2 : "currentColor"}
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        style={{ 
          flexShrink: 0, 
          filter: isActive ? `drop-shadow(0 0 8px ${T.violetG})` : 'none',
          transition: 'all 0.2s'
        }}
      >
        {item.icon}
      </svg>
      {!collapsed && (
        <span style={{
          fontFamily: T.sans,
          fontSize: 13,
          fontWeight: isActive ? 600 : 400,
          letterSpacing: '0.01em',
          whiteSpace: 'nowrap',
        }}>
          {item.id}
        </span>
      )}
      {isActive && (
        <div style={{
          position: 'absolute',
          right: -1,
          top: '50%',
          transform: 'translateY(-50%)',
          width: 2,
          height: 14,
          background: T.violet2,
          borderRadius: 1,
        }} />
      )}
    </button>
  )
}

// iOS em destaque; Mono disponível mas recolhido (não polui a Sidebar).
const PRIMARY_THEME_KEYS: ThemeKey[] = ['dark-ios', 'light-ios']
const ALT_THEME_KEYS: ThemeKey[] = ['dark-mono', 'light-mono']

export function Sidebar({ active, setActive, connected, activeProfile, onOpenProfile }: SidebarProps) {
  const { T, themeKey, setThemeKey } = useTheme()
  const [collapsed, setCollapsed] = useState(false)
  const [collapseHovered, setCollapseHovered] = useState(false)
  const [footerHovered, setFooterHovered] = useState<string | null>(null)
  // Começa aberto só se o tema ativo for um dos alternativos (não esconder a seleção atual)
  const [showAltThemes, setShowAltThemes] = useState<boolean>(() => ALT_THEME_KEYS.includes(themeKey))

  return (
    <div style={{
      width: collapsed ? 80 : 180,
      flexShrink: 0,
      background: T.s1,
      borderRight: `1px solid ${T.border}`,
      display: 'flex',
      flexDirection: 'column',
      padding: '16px 0',
      zIndex: 10,
      transition: 'width 0.3s cubic-bezier(0.16, 1, 0.3, 1)',
      overflow: 'hidden',
    }}>
      {/* Logo + branding */}
      <div style={{
        padding: collapsed ? '0 0 24px' : '0 14px 24px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: collapsed ? 'center' : 'space-between',
        gap: 10,
      }}>

        {!collapsed && (
          <div>
            <div style={{
              fontFamily: T.sans,
              fontSize: 22,
              fontWeight: 600,
              color: T.t1,
              letterSpacing: '-0.02em',
              lineHeight: 1.1,
              whiteSpace: 'nowrap',
            }}>
              Nexus
            </div>
            <div style={{
              fontFamily: T.mono,
              fontSize: 11,
              color: T.t4,
              letterSpacing: '0.08em',
              whiteSpace: 'nowrap',
            }}>
              DESKTOP
            </div>
          </div>
        )}

        {/* Collapse toggle */}
        <button
          className="tactile-btn"
          onClick={() => setCollapsed(c => !c)}
          onMouseEnter={() => setCollapseHovered(true)}
          onMouseLeave={() => setCollapseHovered(false)}
          style={{
            width: 28,
            height: 28,
            flexShrink: 0,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            borderRadius: 8,
            background: collapseHovered ? T.s4 : T.s3,
            border: `1px solid ${T.border}`,
            color: collapseHovered ? T.t2 : T.t4,
            cursor: 'pointer',
            transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
            transform: collapseHovered ? 'scale(1.08)' : 'none',
          }}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            {collapsed
              ? <polyline points="9 18 15 12 9 6" />
              : <polyline points="15 18 9 12 15 6" />}
          </svg>
        </button>
      </div>

      {/* Main nav */}
      <div style={{
        flex: 1,
        padding: collapsed ? '0 12px' : '0 8px',
        display: 'flex',
        flexDirection: 'column',
        gap: 3,
      }}>
        {/* Itens desabilitados (Dispositivo/Plugins/Console) ficam ocultos até serem
            implementados — nav acinzentada passa sensação de "em obras" na demo. */}
        {NAV_ITEMS.filter(item => !item.disabled).map(item => (
          <NavButton
            key={item.id}
            item={item}
            active={active}
            collapsed={collapsed}
            onNavigate={setActive}
          />
        ))}
      </div>

      {/* Footer */}
      <div style={{
        padding: collapsed ? '14px 12px 0' : '14px 8px 0',
        borderTop: `1px solid ${T.border}`,
        display: 'flex',
        flexDirection: 'column',
        gap: 2,
      }}>
        {/* Suporte + Logs */}
        {[
          { label: 'Suporte', icon: <circle cx="12" cy="12" r="10" /> },
          { label: 'Logs', icon: <><line x1="8" y1="6" x2="21" y2="6" /><line x1="8" y1="12" x2="21" y2="12" /><line x1="8" y1="18" x2="21" y2="18" /><line x1="3" y1="6" x2="3.01" y2="6" /><line x1="3" y1="12" x2="3.01" y2="12" /><line x1="3" y1="18" x2="3.01" y2="18" /></> },
        ].map(({ label, icon }) => (
          <button
            key={label}
            className="nav-btn tactile-btn"
            onMouseEnter={() => setFooterHovered(label)}
            onMouseLeave={() => setFooterHovered(null)}
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: collapsed ? 'center' : 'flex-start',
              gap: 9,
              padding: '9px 10px',
              borderRadius: 8,
              background: footerHovered === label ? T.s2 : 'transparent',
              border: `1px solid ${footerHovered === label ? T.border : 'transparent'}`,
              color: footerHovered === label ? T.t2 : T.t3,
              cursor: 'pointer',
              width: '100%',
              textAlign: 'left',
              transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
            }}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" style={{ flexShrink: 0 }}>{icon}</svg>
            {!collapsed && <span style={{ fontFamily: T.sans, fontSize: 13, whiteSpace: 'nowrap' }}>{label}</span>}
          </button>
        ))}

        {/* Perfil de usuário ativo */}
        <div style={{ marginTop: 4 }}>
          <ProfileBadge
            className="tactile-btn"
            activeProfile={activeProfile}
            collapsed={collapsed}
            onClick={onOpenProfile}
          />
        </div>


        {/* Theme switcher — iOS é o padrão em destaque; Mono fica recolhido
            atrás do toggle "alternativos" para não poluir a Sidebar */}
        <div style={{ padding: collapsed ? '12px 0 4px' : '12px 8px 4px', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
          {!collapsed && (
            <div style={{
              width: '100%',
              fontFamily: T.mono,
              fontSize: 7,
              color: T.t4,
              letterSpacing: '0.15em',
              textTransform: 'uppercase',
              marginBottom: 6,
              paddingLeft: 2,
            }}>
              Tema
            </div>
          )}
          <div style={{ display: 'grid', gridTemplateColumns: collapsed ? '1fr' : '1fr 1fr', gap: 4, width: '100%' }}>
            {PRIMARY_THEME_KEYS.map(key => (
              <ThemeButton
                key={key}
                themeKey={themeKey}
                themeId={key}
                theme={THEMES[key]}
                collapsed={collapsed}
                onClick={() => setThemeKey(key)}
              />
            ))}
          </div>
          {!collapsed && (
            <button
              onClick={() => setShowAltThemes(v => !v)}
              style={{
                marginTop: 4,
                padding: '2px 4px',
                background: 'transparent',
                border: 'none',
                cursor: 'pointer',
                fontFamily: T.mono,
                fontSize: 8,
                color: T.t4,
                letterSpacing: '0.08em',
                alignSelf: 'flex-start',
              }}
            >
              {showAltThemes ? '− alternativos' : '+ alternativos'}
            </button>
          )}
          {showAltThemes && (
            <div style={{ display: 'grid', gridTemplateColumns: collapsed ? '1fr' : '1fr 1fr', gap: 4, width: '100%', marginTop: collapsed ? 4 : 2 }}>
              {ALT_THEME_KEYS.map(key => (
                <ThemeButton
                  key={key}
                  themeKey={themeKey}
                  themeId={key}
                  theme={THEMES[key]}
                  collapsed={collapsed}
                  onClick={() => setThemeKey(key)}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
