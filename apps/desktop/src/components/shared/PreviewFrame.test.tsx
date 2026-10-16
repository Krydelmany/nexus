import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { PreviewFrame } from './PreviewFrame'
import css from './preview-frame.css?raw'

describe('PreviewFrame', () => {
  it('renders one sandboxed document at the requested size, marked as loading', () => {
    const markup = renderToStaticMarkup(
      <PreviewFrame srcDoc="<p>oi</p>" title="Prévia" width={420} height={210} />,
    )

    expect(markup).toContain('class="preview-frame"')
    expect(markup).toContain('data-loading="true"')
    expect(markup).toContain('width:420px')
    expect(markup).toContain('height:210px')
    expect(markup.match(/<iframe/g)).toHaveLength(1)
    expect(markup).toContain('sandbox="allow-scripts"')
    expect(markup).toContain('title="Prévia"')
    expect(markup).toContain('&lt;p&gt;oi&lt;/p&gt;')
    expect(markup).toContain('tabindex="-1"')
  })

  it('keeps the caller class and style on the wrapper', () => {
    const markup = renderToStaticMarkup(
      <PreviewFrame srcDoc="x" title="t" width={10} height={10} className="skin-x" style={{ transform: 'scale(0.5)' }} />,
    )

    expect(markup).toContain('class="preview-frame skin-x"')
    expect(markup).toContain('transform:scale(0.5)')
  })
})

describe('preview-frame.css', () => {
  it('keeps the frame from painting an opaque white backing in a dark app', () => {
    // O app declara `color-scheme: dark`; o documento do widget não declara nada. Sem isto o
    // navegador pinta branco atrás do iframe (antes do carregamento e atrás de áreas transparentes).
    expect(css).toMatch(/\.preview-frame__doc\s*\{[^}]*color-scheme:\s*normal/)
  })

  it('fades the new document in instead of swapping abruptly', () => {
    expect(css).toMatch(/\.preview-frame__doc\s*\{[^}]*opacity:\s*0/)
    expect(css).toMatch(/\.preview-frame__doc\s*\{[^}]*transition:\s*opacity/)
    expect(css).toMatch(/\.preview-frame__doc\[data-loaded='true'\]\s*\{\s*opacity:\s*1/)
  })

  it('respects reduced motion', () => {
    expect(css).toMatch(/prefers-reduced-motion: reduce[\s\S]*transition:\s*none/)
  })
})
