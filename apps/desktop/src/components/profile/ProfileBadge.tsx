import { useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import type { UserProfile } from '../../types/desktop'

interface ProfileBadgeProps {
  activeProfile: UserProfile | null
  collapsed: boolean
  onClick: () => void
  className?: string
}

const AGE_ICON: Record<UserProfile['age_range'], React.ReactNode> = {
  child: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
      <path d="M12 14v4" />
      <path d="M10 16h4" />
    </svg>
  ),
  teen: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
      <path d="M14.5 4.5l1-1" />
      <path d="M17 7l1-1" />
    </svg>
  ),
  adult: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
    </svg>
  ),
  elderly: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
      <path d="M8 11h8" />
    </svg>
  ),
}

export function ProfileBadge({ activeProfile, collapsed, onClick, className }: ProfileBadgeProps) {
  const { T } = useTheme()
  const [hovered, setHovered] = useState(false)

  const icon = activeProfile ? AGE_ICON[activeProfile.age_range] : (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
    </svg>
  )
  const name = activeProfile?.name ?? 'Sem perfil'
  const isAdaptive = activeProfile && activeProfile.id !== 'default'

  return (
    <button
      className={className}
      onClick={onClick}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: collapsed ? 'center' : 'flex-start',
        gap: 9,
        padding: collapsed ? '8px 0' : '8px 10px',
        borderRadius: 8,
        background: hovered ? T.violetG : 'transparent',
        border: `1px solid ${hovered ? T.borderV : 'transparent'}`,
        color: isAdaptive ? T.violet2 : T.t3,
        cursor: 'pointer',
        width: '100%',
        textAlign: 'left',
        transition: 'all 0.2s cubic-bezier(0.16, 1, 0.3, 1)',
      }}
      title={activeProfile ? `Perfil ativo: ${activeProfile.name}` : 'Configurar perfil de usuário'}
    >
      <span style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        width: 24, height: 24,
        flexShrink: 0,
        color: isAdaptive ? T.violet2 : T.t3,
      }}>
        {icon}
      </span>
      {!collapsed && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 1, minWidth: 0, flex: 1 }}>
          <span style={{
            fontFamily: T.mono,
            fontSize: 8,
            color: T.t4,
            letterSpacing: '0.12em',
            textTransform: 'uppercase',
            lineHeight: 1,
          }}>
            Perfil
          </span>
          <span style={{
            fontFamily: T.sans,
            fontSize: 12,
            fontWeight: 500,
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            lineHeight: 1.2,
          }}>
            {name}
          </span>
        </div>
      )}

    </button>
  )
}
