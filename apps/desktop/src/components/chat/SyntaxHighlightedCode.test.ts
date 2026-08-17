import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import SyntaxHighlightedCode from './SyntaxHighlightedCode'

function renderCode(language: string, code: string): string {
  return renderToStaticMarkup(createElement(SyntaxHighlightedCode, {
    code,
    language,
    fontFamily: 'monospace',
  }))
}

describe('SyntaxHighlightedCode', () => {
  it('highlights registered shorthand language names', () => {
    const highlighted = renderCode('ts', 'const ready: boolean = true')
    const unknown = renderCode('unknown-language', 'const ready: boolean = true')

    expect((highlighted.match(/<span/g) ?? []).length).toBeGreaterThan(
      (unknown.match(/<span/g) ?? []).length,
    )
  })

  it('renders unknown languages as readable plain code', () => {
    const markup = renderCode('unknown-language', 'value = 42')

    expect(markup).toContain('value = 42')
  })
})
