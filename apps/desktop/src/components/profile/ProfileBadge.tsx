import { useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import type { UserProfile } from '../../types/desktop'

interface ProfileBadgeProps {
  activeProfile: UserProfile | null
  collapsed: boolean
  onClick: () => void
}

const AGE_ICON: Record<UserProfile['age_range'], string> = {
  child: '🧒',
  teen: '🧑',
  adult: '👤',
  elderly: '🧓',
}

export function ProfileBadge({ activeProfile, collapsed, onClick }: ProfileBadgeProps) {
  const { T } = useTheme()
  const [hovered, setHovered] = useState(false)

  const icon = activeProfile ? AGE_ICON[activeProfile.age_range] : '👤'
  const name = activeProfile?.name ?? 'Sem perfil'
  const isAdaptive = activeProfile && activeProfile.id !== 'default'

  return (
    <button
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
        fontSize: 16,
        lineHeight: 1,
        flexShrink: 0,
        filter: isAdaptive ? 'none' : 'grayscale(0.5)',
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
      {!collapsed && isAdaptive && (
        <span style={{
          width: 6,
          height: 6,
          borderRadius: '50%',
          background: T.violet2,
          boxShadow: `0 0 6px ${T.violet2}`,
          flexShrink: 0,
        }} />
      )}
    </button>
  )
}
