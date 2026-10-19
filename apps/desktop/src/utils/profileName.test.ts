import { describe, expect, it } from 'vitest'
import { profileFirstName, profileInitials } from './profileName'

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

describe('profileInitials', () => {
  it('takes the first letters of the first and last names', () => {
    expect(profileInitials({ first_name: 'giovani', last_name: 'Claro Moraes', name: '' })).toBe('GM')
  })

  it('uses a single initial when there is only one name', () => {
    expect(profileInitials({ first_name: 'Ana', last_name: '', name: 'Ana' })).toBe('A')
  })

  it('falls back to the composed name and is empty without a profile', () => {
    expect(profileInitials({ first_name: '', last_name: '', name: 'Maria Souza' })).toBe('MS')
    expect(profileInitials(null)).toBe('')
  })
})
