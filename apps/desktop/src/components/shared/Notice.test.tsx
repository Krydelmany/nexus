import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { Notice } from './Notice'

describe('Notice', () => {
  it('announces errors as alerts and everything else as status', () => {
    expect(renderToStaticMarkup(<Notice kind="error">Falhou</Notice>)).toContain('role="alert"')
    for (const kind of ['success', 'info', 'warning'] as const) {
      expect(renderToStaticMarkup(<Notice kind={kind}>Ok</Notice>)).toContain('role="status"')
    }
  })

  it('carries the tone in data-kind and keeps the text readable beside a decorative icon', () => {
    const markup = renderToStaticMarkup(<Notice kind="success">Salva como <strong>Neon</strong></Notice>)

    expect(markup).toContain('data-kind="success"')
    expect(markup).toContain('aria-hidden="true"')
    expect(markup).toContain('Salva como <strong>Neon</strong>')
  })

  it('has a compact form for cards and a hook for caller classes', () => {
    const markup = renderToStaticMarkup(<Notice kind="info" compact className="extra">Dica</Notice>)

    expect(markup).toContain('data-compact="true"')
    expect(markup).toContain('class="nx-notice extra"')
  })
})
