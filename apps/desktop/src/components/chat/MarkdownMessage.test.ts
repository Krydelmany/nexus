import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import MarkdownMessage from './MarkdownMessage'

function renderMessage(content: string, animateText = false): string {
  return renderToStaticMarkup(
    createElement(
      ThemeProvider,
      null,
      createElement(MarkdownMessage, { content, animateText }),
    ),
  )
}

describe('MarkdownMessage', () => {
  it('renders typed GFM components in a completed response', () => {
    const markup = renderMessage([
      '# Checklist',
      '',
      '- [x] Tipagem concluída',
      '',
      '```ts',
      'const ready = true',
      '```',
      '',
      '| Item | Estado |',
      '| --- | --- |',
      '| Lint | OK |',
    ].join('\n'))

    expect(markup).toContain('<h1')
    expect(markup).toContain('type="checkbox"')
    expect(markup).toContain('checked=""')
    expect(markup).toContain('class="language-ts"')
    expect(markup).toContain('ready')
    expect(markup).toContain('<table')
    expect(markup).not.toContain('flow-token')
  })

  it('animates text tokens only while the response is streaming', () => {
    const markup = renderMessage('**Resposta** em fluxo', true)

    expect(markup).toContain('flow-token')
    expect(markup).toContain('<strong')
    expect(markup).toContain('Resposta')
  })
})
