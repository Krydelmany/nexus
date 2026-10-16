import { describe, expect, it } from 'vitest'
import { profileFirstName } from './profileName'

describe('profileFirstName', () => {
  it('prefers first_name over the composed full name', () => {
    expect(profileFirstName({ first_name: 'Giovani', name: 'Giovani Claro Moraes' })).toBe('Giovani')
  })

  it('falls back to the first word of name for older profiles', () => {
    expect(profileFirstName({ first_name: '', name: 'Maria Souza' })).toBe('Maria')
  })

  it('is empty when there is no profile', () => {
    expect(profileFirstName(null)).toBe('')
    expect(profileFirstName(undefined)).toBe('')
  })
})
