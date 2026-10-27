import type { SyntaxHighlighterProps } from 'react-syntax-highlighter'
import SyntaxHighlighter from 'react-syntax-highlighter/dist/esm/prism-light'
import python from 'react-syntax-highlighter/dist/esm/languages/prism/python'
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism'

// Só Python: o código dos plugins do LED é sempre Python, e o pedaço baixado fica pequeno.
SyntaxHighlighter.registerLanguage('python', python)

const THEME = vscDarkPlus as NonNullable<SyntaxHighlighterProps['style']>
const FONT = "var(--font-mono), 'JetBrains Mono', Consolas, monospace"

/** Python com as cores do VS Code (Dark+) e o número de cada linha, como no editor. */
export default function PluginCodeHighlight({ code }: { code: string }) {
  return (
    <SyntaxHighlighter
      style={THEME}
      language="python"
      PreTag="div"
      showLineNumbers
      lineNumberStyle={{ minWidth: '2.6em', paddingRight: '1.4em', color: '#6e7681', textAlign: 'right', userSelect: 'none' }}
      customStyle={{ margin: 0, padding: '12px 0', background: 'transparent', fontSize: 'calc(12.5px * var(--ui-scale, 1))', lineHeight: 1.6, fontFamily: FONT }}
      codeTagProps={{ style: { fontFamily: FONT, tabSize: 4 } }}
    >
      {code}
    </SyntaxHighlighter>
  )
}
