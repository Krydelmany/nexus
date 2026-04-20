import { useCallback, useEffect, useState } from 'react'
import type { UserProfile, UserProfileState, UserProfileSocketPayload } from '../types/desktop'
import { SERVER_URL } from '../config'

interface UseUserProfileResult {
  state: UserProfileState | null
  profiles: UserProfile[]
  activeProfile: UserProfile | null
  loading: boolean
  error: string | null
  setActive: (id: string) => Promise<void>
  upsert: (profile: UserProfile) => Promise<void>
  remove: (id: string) => Promise<void>
  refresh: () => Promise<void>
  applySocketUpdate: (payload: UserProfileSocketPayload) => void
}

export function useUserProfile(): UseUserProfileResult {
  const [state, setState] = useState<UserProfileState | null>(null)
  const [activeProfile, setActiveProfile] = useState<UserProfile | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      setLoading(true)
      const res = await fetch(`${SERVER_URL}/api/user_profile`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data: UserProfileSocketPayload = await res.json()
      setState(data.state)
      setActiveProfile(data.active_profile ?? null)
      setError(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const setActive = useCallback(async (id: string) => {
    const res = await fetch(`${SERVER_URL}/api/user_profile/active`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id }),
    })
    const data = await res.json()
    if (data.status === 'error') throw new Error(data.message)
    setState(data.state)
    setActiveProfile(data.active_profile ?? null)
  }, [])

  const upsert = useCallback(async (profile: UserProfile) => {
    const res = await fetch(`${SERVER_URL}/api/user_profile`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile),
    })
    const data = await res.json()
    if (data.status === 'error') throw new Error(data.message)
    setState(data.state)
    setActiveProfile(data.active_profile ?? null)
  }, [])

  const remove = useCallback(async (id: string) => {
    const res = await fetch(`${SERVER_URL}/api/user_profile/${id}`, { method: 'DELETE' })
    const data = await res.json()
    if (data.status === 'error') throw new Error(data.message)
    setState(data.state)
    setActiveProfile(data.active_profile ?? null)
  }, [])

  const applySocketUpdate = useCallback((payload: UserProfileSocketPayload) => {
    setState(payload.state)
    setActiveProfile(payload.active_profile ?? null)
  }, [])

  return {
    state,
    profiles: state?.profiles ?? [],
    activeProfile,
    loading,
    error,
    setActive,
    upsert,
    remove,
    refresh,
    applySocketUpdate,
  }
}
