import { describe, expect, it } from 'vitest'
import { formatClock, formatFullDate } from './clock'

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
