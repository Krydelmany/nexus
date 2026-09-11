import { describe, expect, it } from 'vitest'
import { quickActionConfirmation } from './quickActionFeedback'

describe('quickActionConfirmation', () => {
  it('uses a ready Nexus reply instead of a technical status line', () => {
    expect(quickActionConfirmation('Clima em São Paulo'))
      .toBe('Pronto, adicionei Clima em São Paulo ao dispositivo.')
  })
})
