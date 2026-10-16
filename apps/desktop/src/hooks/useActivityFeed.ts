import { useCallback, useEffect, useRef, useState } from 'react'
import {
  isActivityEvent,
  requestActivity,
  requestClearActivity,
  type ActivityEvent,
} from '../components/activity/activityApi'
import { appendOlder, mergeLiveEvent, reconcilePage } from '../components/activity/activityModel'

/** Disparado pelo socket quando o Core registra um evento novo. */
export const ACTIVITY_EVENT = 'nexus:activity-event'

export type ActivityPhase = 'loading' | 'ready' | 'error'

interface FeedState {
  phase: ActivityPhase
  events: ActivityEvent[]
  /** Quantos eventos o Core tem (a lista na tela pode ter menos). */
  total: number
  error: string | null
}

const INITIAL: FeedState = { phase: 'loading', events: [], total: 0, error: null }

/**
 * O diário de atividade: a primeira página do Core, eventos ao vivo pelo socket e
 * páginas mais antigas sob demanda. Recarrega quando a conexão com o Core volta.
 */
export function useActivityFeed(connected: boolean) {
  const [state, setState] = useState<FeedState>(INITIAL)
  const [loadingMore, setLoadingMore] = useState(false)
  const [reloadToken, setReloadToken] = useState(0)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => { mountedRef.current = false }
  }, [])

  useEffect(() => {
    if (!connected) return
    const controller = new AbortController()
    requestActivity({ signal: controller.signal })
      .then(page => setState(current => ({
        phase: 'ready',
        events: reconcilePage(current.events, page.events),
        total: page.total,
        error: null,
      })))
      .catch(error => {
        if (controller.signal.aborted) return
        // Com dados na tela, a falha de uma atualização não apaga o que já foi carregado.
        setState(current => ({
          ...current,
          phase: current.events.length > 0 ? 'ready' : 'error',
          error: error instanceof Error ? error.message : 'Não foi possível carregar a atividade.',
        }))
      })
    return () => controller.abort()
  }, [connected, reloadToken])

  useEffect(() => {
    const onEvent = (event: Event) => {
      const incoming = (event as CustomEvent).detail
      if (!isActivityEvent(incoming)) return
      setState(current => ({
        ...current,
        phase: current.phase === 'error' ? 'ready' : current.phase,
        events: mergeLiveEvent(current.events, incoming),
        total: current.total + 1,
      }))
    }
    window.addEventListener(ACTIVITY_EVENT, onEvent)
    return () => window.removeEventListener(ACTIVITY_EVENT, onEvent)
  }, [])

  const reload = useCallback(() => {
    setState(current => ({ ...current, phase: current.events.length > 0 ? current.phase : 'loading', error: null }))
    setReloadToken(token => token + 1)
  }, [])

  const loadMore = useCallback(async () => {
    const oldest = state.events[state.events.length - 1]
    if (!oldest || loadingMore) return
    setLoadingMore(true)
    try {
      const page = await requestActivity({ before: oldest.id })
      if (mountedRef.current) {
        setState(current => ({ ...current, events: appendOlder(current.events, page.events), error: null }))
      }
    } catch (error) {
      if (mountedRef.current) {
        setState(current => ({
          ...current,
          error: error instanceof Error ? error.message : 'Não foi possível carregar mais.',
        }))
      }
    } finally {
      if (mountedRef.current) setLoadingMore(false)
    }
  }, [state.events, loadingMore])

  const clear = useCallback(async () => {
    try {
      await requestClearActivity()
      if (mountedRef.current) setState({ phase: 'ready', events: [], total: 0, error: null })
    } catch (error) {
      if (mountedRef.current) {
        setState(current => ({
          ...current,
          error: error instanceof Error ? error.message : 'Não foi possível limpar a atividade.',
        }))
      }
    }
  }, [])

  return { ...state, loadingMore, reload, loadMore, clear }
}
