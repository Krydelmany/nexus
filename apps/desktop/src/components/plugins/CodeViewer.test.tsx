import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { indentationText } from './actionCandidatesModel'
import { CodeViewer } from './CodeViewer'
import PluginCodeHighlight from './PluginCodeHighlight'

const CODE = 'def handle_event(client, event, state):\r\n    return {"status": "ok"}\r\n'

describe('the plugin code viewer', () => {
  it('shows the file like an editor: name, lines and status bar', () => {
    const html = renderToStaticMarkup(createElement(CodeViewer, { code: CODE, open: true }))

    expect(html).toContain('backend.py')
    expect(html).toContain('Ler o código (2 linhas)')
    expect(html).toContain('Espaços: 4')
    expect(html).toContain('Somente leitura')
    expect(html).toContain('def handle_event(client, event, state):')
    expect(html).not.toContain('\r')
  })

  it('colors Python and numbers every line', () => {
    const html = renderToStaticMarkup(createElement(PluginCodeHighlight, { code: CODE.replace(/\r/g, '') }))

    expect(html).toContain('style="color:#569CD6">def</span>')
    expect(html).toContain('linenumber')
  })

  it('names the indentation it finds', () => {
    expect(indentationText('def f():\n\treturn 1')).toBe('Tabs')
    expect(indentationText('x = 1')).toBe('Sem indentação')
    expect(indentationText('if x:\n  y()')).toBe('Espaços: 2')
  })
})
