import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { HtmlWidget } from './HtmlWidget'

describe('HtmlWidget', () => {
  it('keeps the iframe from painting an opaque white backing in the dark device', () => {
    const markup = renderToStaticMarkup(
      <HtmlWidget
        widget={{
          id: 'h',
          type: 'html',
          label: 'Frase',
          html: '<body style="background:rgba(255,255,255,.03)">oi</body>',
          size: 'medium',
        }}
        effectiveCols={2}
        layoutColumns={4}
      />,
    )
    expect(markup).toMatch(/<iframe[^>]*style="[^"]*color-scheme:\s*normal/)
  })

  const render = (html: string, mode: 'light' | 'dark', theme?: Record<string, string>) =>
    renderToStaticMarkup(
      <HtmlWidget
        widget={{ id: 'h', type: 'html', label: 'Frase', html, size: 'medium' }}
        effectiveCols={2}
        layoutColumns={4}
        mode={mode}
        theme={theme}
      />,
    )
  const ADAPTIVE = '<style>body{background:var(--surface-1);color:var(--text-primary)}</style><p>oi</p>'
  // O srcdoc vai escapado no atributo; o token claro de --surface-1 é #FFFFFF.
  const LIGHT_SURFACE = /--surface-1: #FFFFFF;/

  it('injects the light tokens into a token-only widget in light mode', () => {
    expect(render(ADAPTIVE, 'light')).toMatch(LIGHT_SURFACE)
    expect(render(ADAPTIVE, 'dark')).not.toMatch(LIGHT_SURFACE)
  })

  it('keeps a widget with hardcoded colors on the dark tokens in light mode', () => {
    const fixed = '<style>body{background:var(--surface-1)}.q{color:#B9BFC6}</style><p>oi</p>'
    expect(render(fixed, 'light')).not.toMatch(LIGHT_SURFACE)
  })

  it('keeps the profile theme on top of the light tokens', () => {
    const markup = render(ADAPTIVE, 'light', { '--surface-1': '#000000' })
    expect(markup).toMatch(/--surface-1: #000000;/)
    expect(markup).not.toMatch(LIGHT_SURFACE)
  })
})
