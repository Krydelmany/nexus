import { renderToStaticMarkup } from 'react-dom/server'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { DeviceStage } from './DeviceStage'


describe('DeviceStage scaling', () => {
  beforeEach(() => {
    vi.stubGlobal('window', {
      innerWidth: 472,
      innerHeight: 270,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })
  })

  it('uses layout zoom instead of rasterizing the stage with transform scale', () => {
    const markup = renderToStaticMarkup(
      <DeviceStage><div>widget</div></DeviceStage>
    )

    expect(markup).toContain('zoom:0.5625')
    expect(markup).not.toContain('transform:scale')
  })
})
