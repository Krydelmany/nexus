import { describe, expect, it } from 'vitest'
import { isTopDialog, pushDialog, removeDialog, trapTabTarget } from './dialogFocus'

describe('trapTabTarget', () => {
  it('lets the browser tab normally through the middle of the dialog', () => {
    expect(trapTabTarget(4, 1, false)).toBeNull()
    expect(trapTabTarget(4, 2, true)).toBeNull()
  })

  it('wraps forward from the last control and backward from the first', () => {
    expect(trapTabTarget(4, 3, false)).toBe(0)
    expect(trapTabTarget(4, 0, true)).toBe(3)
  })

  it('pulls the focus back in when it sits on the panel itself (outside the list)', () => {
    expect(trapTabTarget(4, -1, false)).toBe(0)
    expect(trapTabTarget(4, -1, true)).toBe(3)
  })

  it('does nothing when there is nothing to focus', () => {
    expect(trapTabTarget(0, -1, false)).toBeNull()
  })
})

describe('dialog stack', () => {
  it('only reports the most recently opened dialog as the top one', () => {
    const profile = Symbol('profile')
    const confirm = Symbol('confirm')
    pushDialog(profile)
    pushDialog(confirm)

    expect(isTopDialog(confirm)).toBe(true)
    expect(isTopDialog(profile)).toBe(false)

    removeDialog(confirm)
    expect(isTopDialog(profile)).toBe(true)

    removeDialog(profile)
    expect(isTopDialog(profile)).toBe(false)
  })
})
