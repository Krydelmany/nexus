import { useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import type { UserProfile } from '../../types/desktop'
import { profileFirstName } from '../../utils/profileName'

interface ProfileBadgeProps {
  activeProfile: UserProfile | null
  collapsed: boolean
  onClick: () => void
  className?: string
}

export function ProfileBadge({ activeProfile, collapsed, onClick, className }: ProfileBadgeProps) {
  const { T } = useTheme()
  const [hovered, setHovered] = useState(false)

  const icon = (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="9" />
      <circle cx="12" cy="9" r="3" />
      <path d="M6.5 19c.8-2.5 2.8-4 5.5-4s4.7 1.5 5.5 4" />
    </svg>
  )
  const name = profileFirstName(activeProfile) || 'Sem perfil'
  const profileLabel = activeProfile ? 'Perfil ativo' : 'Configurar perfil'

  return (
    <button
      className={className}
      onClick={onClick}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      aria-label={activeProfile ? `Abrir perfil de ${name}` : 'Configurar perfil de usuário'}
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: collapsed ? 'center' : 'flex-start',
        gap: 6,
        padding: collapsed ? '8px 0' : '8px 7px',
        borderRadius: 'var(--nexus-radius-control)',
        background: hovered ? T.s2 : 'transparent',
        border: `1px solid ${hovered ? T.border : 'transparent'}`,
        color: T.t1,
        cursor: 'pointer',
        width: '100%',
        textAlign: 'left',
        transition: 'background var(--nexus-motion-fast), border-color var(--nexus-motion-fast)',
      }}
      title={activeProfile ? `Perfil ativo: ${name}` : 'Configurar perfil de usuário'}
    >
      <span style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        width: 26, height: 26,
        flexShrink: 0,
        color: T.t2,
      }}>
        {icon}
      </span>
      {!collapsed && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 1, minWidth: 0, flex: 1 }}>
          <span style={{
            fontFamily: T.sans,
            fontSize: 'calc(10px * var(--ui-scale, 1))',
            color: T.t3,
            letterSpacing: '0.01em',
            lineHeight: 1,
            whiteSpace: 'nowrap',
          }}>
            {profileLabel}
          </span>
          <span style={{
            fontFamily: T.sans,
            fontSize: 'calc(13px * var(--ui-scale, 1))',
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
