import { describe, expect, it } from 'vitest'
import { formatClock, formatFullDate, formatShortDate, greetingFor } from './clock'

describe('formatClock', () => {
  it('pads hours and minutes for the rail', () => {
    expect(formatClock(new Date(2026, 8, 17, 9, 5))).toBe('09:05')
  })

  it('uses 24h at midnight', () => {
    expect(formatClock(new Date(2026, 8, 17, 0, 0))).toBe('00:00')
  })
})

describe('formatFullDate', () => {
  it('formats pt-BR weekday, day and month', () => {
    const text = formatFullDate(new Date(2026, 8, 17))
    expect(text).toContain('17')
    expect(text.toLowerCase()).toContain('setembro')
  })
})

describe('greetingFor', () => {
  it('follows the time of day and adds the name when there is one', () => {
    expect(greetingFor(new Date(2026, 8, 17, 3, 0))).toBe('Boa madrugada')
    expect(greetingFor(new Date(2026, 8, 17, 9, 0), 'Maria')).toBe('Bom dia, Maria')
    expect(greetingFor(new Date(2026, 8, 17, 15, 0), '  Maria ')).toBe('Boa tarde, Maria')
    expect(greetingFor(new Date(2026, 8, 17, 21, 0), '')).toBe('Boa noite')
  })
})

describe('formatShortDate', () => {
  it('reads like a phone status bar, without abbreviation dots', () => {
    expect(formatShortDate(new Date(2026, 9, 15, 9, 0))).toBe('qui, 15 out')
  })
})
