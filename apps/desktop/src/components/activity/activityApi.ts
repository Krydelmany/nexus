import { SERVER_URL } from '../../config'

export type ActivityCategory = 'panel' | 'assistant' | 'device' | 'system'
export type ActivityActor = 'user' | 'assistant' | 'device' | 'system'
export type ActivitySeverity = 'info' | 'warning' | 'error'

export interface ActivityEvent {
  id: string
  /** ISO 8601 em UTC. */
  ts: string
  category: ActivityCategory
  kind: string
  title: string
  detail?: string
  actor: ActivityActor
  severity: ActivitySeverity
  widget_id?: string
  meta?: Record<string, string | number | boolean | null>
}

export interface ActivityPage {
  events: ActivityEvent[]
  /** Quantos eventos existem no total (não só nesta página). */
  total: number
}

const CATEGORIES: readonly string[] = ['panel', 'assistant', 'device', 'system']
const ACTORS: readonly string[] = ['user', 'assistant', 'device', 'system']
const SEVERITIES: readonly string[] = ['info', 'warning', 'error']

export function isActivityEvent(value: unknown): value is ActivityEvent {
  if (!value || typeof value !== 'object') return false
  const event = value as Record<string, unknown>
  return typeof event.id === 'string' && event.id.length > 0
    && typeof event.ts === 'string' && !Number.isNaN(Date.parse(event.ts))
    && typeof event.kind === 'string'
    && typeof event.title === 'string' && event.title.length > 0
    && CATEGORIES.includes(event.category as string)
    && ACTORS.includes(event.actor as string)
    && SEVERITIES.includes(event.severity as string)
    && (event.detail === undefined || typeof event.detail === 'string')
    && (event.meta === undefined || (typeof event.meta === 'object' && event.meta !== null))
}

export async function requestActivity(
  { limit = 200, before, signal }: { limit?: number; before?: string; signal?: AbortSignal } = {},
): Promise<ActivityPage> {
  const query = new URLSearchParams({ limit: String(limit) })
  if (before) query.set('before', before)
  const failure = 'Não foi possível carregar a atividade.'

  let response: Response
  try {
    response = await fetch(`${SERVER_URL}/api/activity?${query}`, { signal })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new Error(failure)
  }
  if (!response.ok) throw new Error(failure)

  let data: unknown
  try {
    data = await response.json()
  } catch {
    throw new Error(failure)
  }
  if (!data || typeof data !== 'object' || !Array.isArray((data as { events?: unknown }).events)) {
    throw new Error(failure)
  }
  const { events, total } = data as { events: unknown[]; total?: unknown }
  return {
    events: events.filter(isActivityEvent),
    total: typeof total === 'number' ? total : events.length,
  }
}

export async function requestClearActivity(): Promise<void> {
  const failure = 'Não foi possível limpar a atividade.'
  let response: Response
  try {
    response = await fetch(`${SERVER_URL}/api/activity`, { method: 'DELETE' })
  } catch {
    throw new Error(failure)
  }
  if (!response.ok) throw new Error(failure)
}
