import { useState } from 'react'
import type { NavPage, UserProfile } from '../../types/desktop'
import { useTheme } from '../../contexts/ThemeContext'
import { ProfileBadge } from '../profile/ProfileBadge'

interface SidebarProps {
  active: NavPage
  setActive: (page: NavPage) => void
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
        color: isActive ? T.t1 : item.disabled ? T.t4 : T.t1,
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
          fontSize: 'calc(13px * var(--ui-scale, 1))',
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

export function Sidebar({ active, setActive, activeProfile, onOpenProfile }: SidebarProps) {
  const { T } = useTheme()
  const [collapsed, setCollapsed] = useState(false)
  const [collapseHovered, setCollapseHovered] = useState(false)
  const [footerHovered, setFooterHovered] = useState<string | null>(null)
  const [settingsHovered, setSettingsHovered] = useState(false)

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
              fontSize: 'calc(22px * var(--ui-scale, 1))',
              fontWeight: 600,
              color: T.t1,
              letterSpacing: '-0.02em',
              lineHeight: 1.1,
              whiteSpace: 'nowrap',
            }}>
              Nexus
            </div>
            <div style={{
              fontFamily: T.sans,
              fontSize: 'calc(11px * var(--ui-scale, 1))',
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
            {!collapsed && <span style={{ fontFamily: T.sans, fontSize: 'calc(13px * var(--ui-scale, 1))', whiteSpace: 'nowrap' }}>{label}</span>}
          </button>
        ))}

        {/* Perfil de usuário + configurações */}
        <div style={{ marginTop: 4, display: 'flex', alignItems: 'stretch', gap: 4 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
          <ProfileBadge
            className="tactile-btn"
            activeProfile={activeProfile}
            collapsed={collapsed}
            onClick={onOpenProfile}
          />
          </div>
          <button
            className="tactile-btn"
            onClick={() => setActive('settings')}
            onMouseEnter={() => setSettingsHovered(true)}
            onMouseLeave={() => setSettingsHovered(false)}
            title="Configurações"
            aria-label="Abrir configurações"
            style={{
              width: 34, flexShrink: 0, borderRadius: 8,
              background: settingsHovered ? T.s2 : 'transparent', border: `1px solid ${settingsHovered ? T.border : 'transparent'}`,
              color: settingsHovered ? T.t1 : T.t2, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
              transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
            }}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" aria-hidden="true">
              <line x1="4" y1="6" x2="20" y2="6" />
              <line x1="4" y1="12" x2="20" y2="12" />
              <line x1="4" y1="18" x2="20" y2="18" />
              <circle cx="9" cy="6" r="2" fill={T.s2} />
              <circle cx="15" cy="12" r="2" fill={T.s2} />
              <circle cx="11" cy="18" r="2" fill={T.s2} />
            </svg>
          </button>
        </div>
      </div>
    </div>
  )
}
