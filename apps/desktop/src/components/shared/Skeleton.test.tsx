import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { Skeleton, SkeletonRegion, SkeletonText } from './Skeleton'

describe('Skeleton', () => {
  it('is decorative and carries its own size', () => {
    const markup = renderToStaticMarkup(<Skeleton width={120} height={20} radius={10} />)

    expect(markup).toContain('aria-hidden="true"')
    expect(markup).toContain('width:120px')
    expect(markup).toContain('height:20px')
    expect(markup).toContain('border-radius:10px')
  })

  it('draws paragraphs with a shorter last line', () => {
    const markup = renderToStaticMarkup(<SkeletonText lines={3} />)

    expect((markup.match(/nx-skeleton"/g) ?? [])).toHaveLength(3)
    expect(markup).toContain('width:62%')
  })

  it('tells screen readers what is loading while the blocks stay silent', () => {
    const markup = renderToStaticMarkup(
      <SkeletonRegion label="Carregando atividade"><Skeleton /></SkeletonRegion>,
    )

    expect(markup).toContain('role="status"')
    expect(markup).toContain('aria-busy="true"')
    expect(markup).toContain('>Carregando atividade</span>')
  })
})
