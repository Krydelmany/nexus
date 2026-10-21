import { describe, expect, it } from 'vitest'
import { resolveBackendUrl } from './backendUrl'

describe('resolveBackendUrl', () => {
  it('prefers an explicit VITE_BACKEND_URL', () => {
    expect(resolveBackendUrl('http://localhost:8000', '192.168.1.31')).toBe('http://localhost:8000')
  })

  it('derives the backend from the host serving the desktop', () => {
    expect(resolveBackendUrl('', '192.168.1.31')).toBe('http://192.168.1.31:8000')
    expect(resolveBackendUrl(undefined, 'localhost')).toBe('http://localhost:8000')
  })

  it('falls back to localhost without a hostname', () => {
    expect(resolveBackendUrl(' ', '')).toBe('http://localhost:8000')
  })
})
