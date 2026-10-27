import type { ActionSpecDocument } from 'shared-types'
import { limitLines, triggerLines } from './pluginProposalModel'

// Um ícone por pergunta, para achar a linha sem ler o rótulo.
const ICONS = {
  when: <path d="M13 3 5 13.5h6L10 21l8-10.5h-6L13 3Z" />,
  does: <><path d="M9 18h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3Z" /></>,
  limits: <path d="M12 3 5 6v5c0 4.4 3 8.3 7 10 4-1.7 7-5.6 7-10V6l-7-3Z" />,
}

function Label({ icon, children }: { icon: keyof typeof ICONS; children: string }) {
  return (
    <dt>
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {ICONS[icon]}
      </svg>
      {children}
    </dt>
  )
}

/**
 * O plugin em três linhas, como uma automação: quando ele age, o que faz com o
 * LED e os limites que o Nexus garante sozinho. Os limites ficam recolhidos.
 */
export function HowItWorks({ spec, summary }: { spec: ActionSpecDocument | null; summary: string | null }) {
  const triggers = spec ? triggerLines(spec) : []
  const limits = spec ? limitLines(spec) : []
  return (
    <dl className="pl-how">
      {triggers.length > 0 && (
        <div className="pl-how__row">
          <Label icon="when">Quando</Label>
          <dd><ul>{triggers.map(line => <li key={line}>{line}</li>)}</ul></dd>
        </div>
      )}
      {summary && (
        <div className="pl-how__row">
          <Label icon="does">O que faz</Label>
          <dd>{summary}</dd>
        </div>
      )}
      {limits.length > 0 && (
        <div className="pl-how__row">
          <Label icon="limits">Limites</Label>
          <dd>
            <details className="pl-more">
              <summary>{limits[0]}</summary>
              <ul>{limits.slice(1).map(line => <li key={line}>{line}</li>)}</ul>
            </details>
          </dd>
        </div>
      )}
    </dl>
  )
}
