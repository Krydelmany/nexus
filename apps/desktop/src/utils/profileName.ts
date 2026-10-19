import type { UserProfile } from '../types/desktop'

/** The name the interface speaks with: the first name only, never the full one. */
export function profileFirstName(profile?: Pick<UserProfile, 'first_name' | 'name'> | null): string {
  if (!profile) return ''
  const first = profile.first_name?.trim()
  if (first) return first
  return profile.name?.trim().split(/\s+/)[0] ?? ''
}

/** Up to two initials for the avatar: first and last name ("Giovani Moraes" → "GM"). */
export function profileInitials(profile?: Pick<UserProfile, 'first_name' | 'last_name' | 'name'> | null): string {
  if (!profile) return ''
  const words = [profile.first_name, profile.last_name].join(' ').trim().split(/\s+/).filter(Boolean)
  const parts = words.length > 0 ? words : (profile.name?.trim().split(/\s+/).filter(Boolean) ?? [])
  if (parts.length === 0) return ''
  const first = parts[0][0]
  const last = parts.length > 1 ? parts[parts.length - 1][0] : ''
  return (first + last).toLocaleUpperCase('pt-BR')
}
