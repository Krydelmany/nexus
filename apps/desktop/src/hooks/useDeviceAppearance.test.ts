import { describe, expect, it } from 'vitest'
import { appearanceFromPayload } from './useDeviceAppearance'

describe('appearanceFromPayload', () => {
  it('reads the mode and background the device is showing', () => {
    expect(appearanceFromPayload({ appearance: 'follow', mode: 'light', aura: true, background: 'dots' }))
      .toEqual({ mode: 'light', background: 'dots' })
  })

  it('falls back to a plain background for unknown styles', () => {
    expect(appearanceFromPayload({ mode: 'dark', background: 'stars' })).toEqual({ mode: 'dark', background: 'plain' })
  })

  it('rejects payloads without a valid mode', () => {
    expect(appearanceFromPayload(null)).toBeNull()
    expect(appearanceFromPayload({ mode: 'sepia' })).toBeNull()
  })
})
