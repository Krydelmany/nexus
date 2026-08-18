import stylesheetText from '../../index.css?raw'
import { describe, expect, it } from 'vitest'

describe('chat input focus treatment', () => {
  it('keeps a single border without a bottom pseudo-element', () => {
    expect(stylesheetText).not.toMatch(/\.input-focus::after\s*\{/)
  })

  it('does not move the composer when it receives focus', () => {
    expect(stylesheetText).not.toMatch(
      /\.input-focus:focus-within\s*\{[^}]*transform\s*:/s,
    )
  })
})
