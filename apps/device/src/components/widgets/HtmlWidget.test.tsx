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
})
