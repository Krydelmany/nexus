import type { CSSProperties, ReactNode } from 'react'
import type { TimelineEntry, TimelineTone } from './pluginTimelineModel'

const ICONS: Record<TimelineTone, ReactNode> = {
  done: <path d="M8 12.5l2.7 2.7L16 9.5" />,
  current: <circle cx="12" cy="12" r="3.2" fill="currentColor" stroke="none" />,
  working: <circle cx="12" cy="12" r="3.2" fill="currentColor" stroke="none" />,
  failed: <path d="M9 9l6 6M15 9l-6 6" />,
  warning: <path d="M12 8v5M12 16h.01" />,
  future: null,
}

// A cor nunca é o único sinal: cada etapa diz em texto em que ponto está.
const TONE_NAMES: Record<TimelineTone, string> = {
  done: 'feito', current: 'agora, com você', working: 'acontecendo agora', failed: 'deu errado', warning: 'atenção', future: 'ainda não',
}

const dateText = (iso: string) => new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })

/** Linha do tempo vertical; `render` põe o conteúdo de uma etapa (código, decisão, botões) embaixo da frase. */
export function Timeline<K extends string>({ entries, label, render }: {
  entries: TimelineEntry<K>[]
  label: string
  render?: (entry: TimelineEntry<K>) => ReactNode
}) {
  return (
    <ol className="pl-timeline" aria-label={label}>
      {entries.map((entry, index) => {
        const content = render?.(entry)
        return (
          <li key={entry.key} className="pl-timeline__item" data-tone={entry.tone} style={{ '--i': index } as CSSProperties}>
            <span className="pl-timeline__dot" aria-hidden="true">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
                {ICONS[entry.tone]}
              </svg>
            </span>
            <div className="pl-timeline__body">
              <div className="pl-timeline__head">
                <span className="pl-timeline__title">{entry.title}</span>
                <span className="nx-visually-hidden"> ({TONE_NAMES[entry.tone]})</span>
                {entry.when && <time className="pl-timeline__when" dateTime={entry.when}>{dateText(entry.when)}</time>}
              </div>
              {entry.text && <p className="pl-timeline__text">{entry.text}</p>}
              {content && <div className="pl-timeline__content">{content}</div>}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
