import { useState } from 'react'
import { useTheme } from '../../contexts/ThemeContext'
import type { UserProfile } from '../../types/desktop'
import { profileFirstName, profileInitials } from '../../utils/profileName'

interface ProfileBadgeProps {
  activeProfile: UserProfile | null
  collapsed: boolean
  onClick: () => void
  className?: string
}

export function ProfileBadge({ activeProfile, collapsed, onClick, className }: ProfileBadgeProps) {
  const { T } = useTheme()
  const [hovered, setHovered] = useState(false)

  const initials = profileInitials(activeProfile)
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
        justifyContent: 'flex-start',
        gap: 6,
        // Padding fixo: o ícone fica no mesmo eixo dos itens da barra nos dois
        // estados; recolher só desbota o nome (sem salto para o centro).
        padding: '8px 9px',
        overflow: 'hidden',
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
      {/* Avatar com as iniciais na cor de destaque do tema; sem perfil, um
          círculo tracejado com "+" convida a criar um. */}
      <span
        aria-hidden="true"
        data-testid="profile-avatar"
        style={{
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          width: 26, height: 26,
          flexShrink: 0,
          borderRadius: '50%',
          background: initials ? T.violetG : 'transparent',
          border: initials ? `1px solid ${T.borderV}` : `1.5px dashed ${T.t4}`,
          color: initials ? T.violet2 : T.t3,
          fontFamily: T.sans,
          fontSize: initials.length > 1 ? 10.5 : 12,
          fontWeight: 600,
          letterSpacing: '0.02em',
          lineHeight: 1,
          transform: hovered ? 'scale(1.08)' : 'none',
          transition: 'transform 320ms cubic-bezier(0.34, 1.56, 0.64, 1)',
        }}
      >
        {initials || (
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
            <path d="M12 5v14M5 12h14" />
          </svg>
        )}
      </span>
      <div aria-hidden={collapsed || undefined} style={{
        display: 'flex', flexDirection: 'column', gap: 1, minWidth: 0, flex: 1,
        opacity: collapsed ? 0 : 1,
        transition: 'opacity var(--nexus-motion-fast) var(--nexus-ease)',
      }}>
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
    </button>
  )
}
