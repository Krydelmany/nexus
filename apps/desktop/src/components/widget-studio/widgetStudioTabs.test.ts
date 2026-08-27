import { describe, expect, it } from 'vitest'
import { nextStudioTabIndex } from './widgetStudioTabs'

describe('Widget Studio keyboard navigation', () => {
  it.each([
    { name: 'ArrowRight advances', current: 0, key: 'ArrowRight', expected: 1 },
    { name: 'ArrowRight wraps', current: 2, key: 'ArrowRight', expected: 0 },
    { name: 'ArrowLeft retreats', current: 2, key: 'ArrowLeft', expected: 1 },
    { name: 'ArrowLeft wraps', current: 0, key: 'ArrowLeft', expected: 2 },
    { name: 'Home selects the first tab', current: 2, key: 'Home', expected: 0 },
    { name: 'End selects the last tab', current: 0, key: 'End', expected: 2 },
  ])('$name', ({ current, key, expected }) => {
    expect(nextStudioTabIndex(current, 3, key)).toBe(expected)
  })

  it('ignores unrelated keys', () => {
    expect(nextStudioTabIndex(1, 3, 'Enter')).toBeNull()
  })
})
