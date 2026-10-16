import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { SizeFootprintPicker } from './SizeFootprintPicker'
import type { SizePlans } from './useSizePlans'

function render(plans?: SizePlans, selected: 'small' | 'medium' = 'small') {
  return renderToStaticMarkup(
    <SizeFootprintPicker
      sizes={['small', 'medium', 'banner']}
      selected={selected}
      defaultSize="small"
      onSelect={vi.fn()}
      onPreview={vi.fn()}
      label="Tamanho de Timer"
      plans={plans}
    />,
  )
}

describe('SizeFootprintPicker', () => {
  it('offers every size when the Core has not simulated them yet', () => {
    const markup = render()

    expect((markup.match(/<button/g) ?? [])).toHaveLength(3)
    expect(markup).not.toContain('disabled')
    expect(markup).not.toContain('não cabe')
  })

  it('disables a size the Core refuses and says why', () => {
    const markup = render({ banner: { status: 'blocked', message: 'Não cabe na grade fixa.' } })

    expect((markup.match(/disabled=""/g) ?? [])).toHaveLength(1)
    expect(markup).toContain('Banner 4×2 — Não cabe na grade fixa.')
    expect(markup).toContain('· não cabe')
  })

  it('never disables the size that is already applied', () => {
    const markup = render({ small: { status: 'blocked', message: 'Não cabe.' } }, 'small')

    expect(markup).not.toContain('disabled')
  })
})
