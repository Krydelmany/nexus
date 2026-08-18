import { describe, expect, it } from 'vitest'
import { closeMenuOnFocusLeave } from './focusBoundary'

describe('closeMenuOnFocusLeave', () => {
  it('closes the model menu when focus moves outside', () => {
    const outsideTarget = {} as EventTarget
    let closed = false

    closeMenuOnFocusLeave(
      { contains: () => false },
      outsideTarget,
      () => { closed = true },
    )

    expect(closed).toBe(true)
  })

  it('keeps the model menu open while focus stays inside', () => {
    const insideTarget = {} as EventTarget
    let closed = false

    closeMenuOnFocusLeave(
      { contains: target => target === insideTarget },
      insideTarget,
      () => { closed = true },
    )

    expect(closed).toBe(false)
  })
})
