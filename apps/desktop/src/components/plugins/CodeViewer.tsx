import { Suspense, lazy, useState } from 'react'
import { indentationText } from './actionCandidatesModel'

const PluginCodeHighlight = lazy(() => import('./PluginCodeHighlight'))

/*
 * O código de um plugin como num editor (VS Code, tema Dark+): aba com o nome do
 * arquivo, números de linha, cores e a barra de status. O texto é mostrado
 * exatamente como vai rodar: a aprovação vale para esses bytes, então a tela não
 * reformata nada (só troca CRLF por LF, que o Python lê igual).
 */

function PythonIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path fill="#4b8bbe" d="M7.9 1C5.2 1 5.4 2.2 5.4 2.2v1.3H8v.4H4.3S2.5 3.7 2.5 6.5s1.6 2.7 1.6 2.7h1V7.9s0-1.6 1.6-1.6h2.7s1.5 0 1.5-1.5V2.6S11.1 1 7.9 1Zm-1.5.9a.5.5 0 1 1 0 1 .5.5 0 0 1 0-1Z" />
      <path fill="#ffd43b" d="M8.1 15c2.7 0 2.5-1.2 2.5-1.2v-1.3H8v-.4h3.7s1.8.2 1.8-2.6-1.6-2.7-1.6-2.7h-1v1.3s0 1.6-1.6 1.6H6.6s-1.5 0-1.5 1.5v2.2S4.9 15 8.1 15Zm1.5-.9a.5.5 0 1 1 0-1 .5.5 0 0 1 0 1Z" />
    </svg>
  )
}

export function CodeViewer({ code, open = false, filename = 'backend.py' }: { code: string; open?: boolean; filename?: string }) {
  const [copied, setCopied] = useState(false)
  const text = code.replace(/\r\n?/g, '\n').replace(/\n$/, '')
  const lines = text.split('\n').length

  const copy = () => {
    void navigator.clipboard?.writeText(text).then(() => {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    }).catch(() => { /* sem permissão: o código continua selecionável */ })
  }

  return (
    <details className="pl-more pl-more--code" open={open}>
      <summary>Ler o código ({lines} linhas)</summary>
      <div className="pl-vscode">
        <div className="pl-vscode__tabs">
          <span className="pl-vscode__tab"><PythonIcon />{filename}</span>
          <button type="button" className="pl-vscode__copy" onClick={copy} aria-live="polite">
            {copied ? 'Copiado' : 'Copiar'}
          </button>
        </div>
        <div className="pl-vscode__body">
          <Suspense fallback={<pre className="pl-vscode__plain"><code>{text}</code></pre>}>
            <PluginCodeHighlight code={text} />
          </Suspense>
        </div>
        <div className="pl-vscode__status">
          <span>Somente leitura</span>
          <span className="pl-vscode__status-right">
            <span>{lines} linhas</span>
            <span>{indentationText(text)}</span>
            <span>UTF-8</span>
            <span>Python</span>
          </span>
        </div>
      </div>
    </details>
  )
}
