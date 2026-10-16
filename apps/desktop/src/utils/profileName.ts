import type { UserProfile } from '../types/desktop'

/** The name the interface speaks with: the first name only, never the full one. */
export function profileFirstName(profile?: Pick<UserProfile, 'first_name' | 'name'> | null): string {
  if (!profile) return ''
  const first = profile.first_name?.trim()
  if (first) return first
  return profile.name?.trim().split(/\s+/)[0] ?? ''
}
