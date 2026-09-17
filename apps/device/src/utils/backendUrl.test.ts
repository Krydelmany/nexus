import { describe, expect, it } from 'vitest'
import { resolveBackendUrl } from './backendUrl'

describe('resolveBackendUrl', () => {
  it('prefers an explicit VITE_BACKEND_URL', () => {
    expect(resolveBackendUrl('https://api.example.dev', '192.168.0.10')).toBe('https://api.example.dev')
  })

  it('derives the backend from the host serving the app (phone on the LAN)', () => {
    expect(resolveBackendUrl('', '192.168.0.10')).toBe('http://192.168.0.10:8000')
    expect(resolveBackendUrl(undefined, 'pi.local')).toBe('http://pi.local:8000')
  })

  it('falls back to localhost when there is no hostname', () => {
    expect(resolveBackendUrl('', '')).toBe('http://localhost:8000')
    expect(resolveBackendUrl(undefined, undefined)).toBe('http://localhost:8000')
  })

  it('ignores a blank configured value', () => {
    expect(resolveBackendUrl('   ', '10.0.0.5')).toBe('http://10.0.0.5:8000')
  })
})
