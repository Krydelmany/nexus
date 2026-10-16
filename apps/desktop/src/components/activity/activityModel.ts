import type { ActivityActor, ActivityEvent } from './activityApi'

export type ActivityFilter = 'all' | 'panel' | 'assistant' | 'device' | 'problems'

export const ACTIVITY_FILTERS: ReadonlyArray<{ key: ActivityFilter; label: string }> = [
  { key: 'all', label: 'Tudo' },
  { key: 'panel', label: 'Painel' },
  { key: 'assistant', label: 'Assistente' },
  { key: 'device', label: 'Dispositivo' },
  { key: 'problems', label: 'Problemas' },
]

export const ACTOR_LABELS: Record<ActivityActor, string> = {
  user: 'Você',
  assistant: 'Assistente',
  device: 'Dispositivo',
  system: 'Sistema',
}

/** Mais que isso a lista deixa de ser um diário e vira um peso para a tela. */
export const MAX_LIVE_EVENTS = 500

export function isProblem(event: ActivityEvent): boolean {
  return event.severity === 'warning' || event.severity === 'error'
}

export function matchesFilter(event: ActivityEvent, filter: ActivityFilter): boolean {
  if (filter === 'all') return true
  if (filter === 'problems') return isProblem(event)
  return event.category === filter
}

function fold(text: string): string {
  return text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
}

/** Busca sem acento e sem caixa, no título, no detalhe e em quem fez. */
export function matchesQuery(event: ActivityEvent, query: string): boolean {
  const needle = fold(query.trim())
  if (!needle) return true
  return fold(`${event.title} ${event.detail ?? ''} ${ACTOR_LABELS[event.actor]}`).includes(needle)
}

export function countByFilter(events: readonly ActivityEvent[]): Record<ActivityFilter, number> {
  const counts: Record<ActivityFilter, number> = { all: events.length, panel: 0, assistant: 0, device: 0, problems: 0 }
  for (const event of events) {
    // "Sistema" não é um filtro próprio: aparece em Tudo e, se for aviso/erro, em Problemas.
    if (event.category !== 'system') counts[event.category] += 1
    if (isProblem(event)) counts.problems += 1
  }
  return counts
}

/** Evento que chegou ao vivo entra no topo; repetido (mesmo id) é ignorado. */
export function mergeLiveEvent(events: readonly ActivityEvent[], incoming: ActivityEvent): ActivityEvent[] {
  if (events.some(event => event.id === incoming.id)) return [...events]
  return [incoming, ...events].slice(0, MAX_LIVE_EVENTS)
}

/**
 * Junta a página que chegou do Core com o que já estava na tela. Evento ao vivo mais novo
 * que a página (chegou durante o carregamento) fica no topo; o resto vem do Core.
 */
export function reconcilePage(current: readonly ActivityEvent[], page: readonly ActivityEvent[]): ActivityEvent[] {
  // Página vazia = o Core não tem nada (o diário foi limpo): nada na tela pode sobreviver.
  const newest = page[0]?.ts
  if (!newest) return []
  const pageIds = new Set(page.map(event => event.id))
  const live = current.filter(event => !pageIds.has(event.id) && event.ts > newest)
  return [...live, ...page].slice(0, MAX_LIVE_EVENTS)
}

/** Acrescenta uma página mais antiga ao fim, sem repetir ids. */
export function appendOlder(current: readonly ActivityEvent[], older: readonly ActivityEvent[]): ActivityEvent[] {
  const known = new Set(current.map(event => event.id))
  return [...current, ...older.filter(event => !known.has(event.id))].slice(0, MAX_LIVE_EVENTS)
}

// ── Tempo ────────────────────────────────────────────────────────────────

function startOfDay(date: Date): number {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime()
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function formatClock(ts: string): string {
  const date = new Date(ts)
  return Number.isNaN(date.getTime())
    ? '--:--'
    : date.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
}

export function formatDayLabel(date: Date, now: Date): string {
  const days = Math.round((startOfDay(now) - startOfDay(date)) / 86_400_000)
  if (days === 0) return 'Hoje'
  if (days === 1) return 'Ontem'
  const sameYear = date.getFullYear() === now.getFullYear()
  return capitalize(date.toLocaleDateString('pt-BR', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    ...(sameYear ? {} : { year: 'numeric' }),
  }))
}

export interface ActivityDay {
  key: string
  label: string
  events: ActivityEvent[]
}

/** Agrupa por dia local, preservando a ordem (do mais novo para o mais antigo). */
export function groupByDay(events: readonly ActivityEvent[], now: Date = new Date()): ActivityDay[] {
  const days: ActivityDay[] = []
  for (const event of events) {
    const date = new Date(event.ts)
    const key = Number.isNaN(date.getTime())
      ? 'unknown'
      : `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}`
    const last = days[days.length - 1]
    if (last && last.key === key) {
      last.events.push(event)
    } else {
      days.push({
        key,
        label: key === 'unknown' ? 'Sem data' : formatDayLabel(date, now),
        events: [event],
      })
    }
  }
  return days
}

export function formatDuration(ms: number): string {
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1).replace('.', ',')} s`
}

// ── O que acompanha um pedido ao assistente ──────────────────────────────

/** Etiquetas curtas de um evento: aprovação, risco, modelo reserva e duração. */
export function eventChips(event: ActivityEvent): string[] {
  const meta = event.meta
  if (event.kind !== 'assistant_request' || !meta) return []
  const chips: string[] = []
  if (meta.auto_approve === true) chips.push('Aplicado automaticamente')
  if (meta.auto_approve === false) chips.push('Aguardou sua aprovação')
  if (meta.risk === 'medium') chips.push('Risco médio')
  if (meta.risk === 'high') chips.push('Risco alto')
  if (meta.fallback === true) chips.push('Modelo reserva')
  if (typeof meta.ms === 'number' && meta.ms > 0) chips.push(formatDuration(meta.ms))
  return chips
}

/** Uma linha de texto por evento, para colar num relato de problema. */
export function describeEvent(event: ActivityEvent): string {
  const when = new Date(event.ts)
  const stamp = Number.isNaN(when.getTime())
    ? '??'
    : `${when.toLocaleDateString('pt-BR')} ${formatClock(event.ts)}`
  const flag = event.severity === 'info' ? '' : ` [${event.severity === 'error' ? 'erro' : 'aviso'}]`
  return `${stamp}${flag} ${event.title}${event.detail ? ` — ${event.detail}` : ''} (${ACTOR_LABELS[event.actor]})`
}
