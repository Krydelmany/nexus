import type { DeviceActivityKind, DeviceActivityPayload } from 'shared-types'

/**
 * Máquina de estados da "aura" do device.
 *
 * Recebe os `device_activity` do backend (início e fim de operações) e entrega uma
 * visão simples para a tela: ocioso, trabalhando, concluído ou com erro.
 *
 *  - Só acende depois de `showAfterMs`: uma operação curta nunca pisca a tela.
 *  - Várias atividades ao mesmo tempo viram uma só (skin > layout > chat).
 *  - Ao terminar, fica `settleMs` em "concluído" (ou "erro") para a luz se despedir.
 *  - Um prazo de segurança (`ttlMs`) apaga atividades cujo "fim" nunca chegou.
 *
 * Os temporizadores são injetáveis para o teste não depender de relógio real.
 */

export type ActivityPhase = 'idle' | 'working' | 'done' | 'error'

export interface ActivityView {
  phase: ActivityPhase
  kind: DeviceActivityKind | null
  targetWidgetId: string | null
}

export const IDLE_ACTIVITY: ActivityView = { phase: 'idle', kind: null, targetWidgetId: null }

const PRIORITY: Record<DeviceActivityKind, number> = { skin: 3, layout: 2, chat: 1 }

export function isDeviceActivityPayload(value: unknown): value is DeviceActivityPayload {
  if (!value || typeof value !== 'object') return false
  const payload = value as Record<string, unknown>
  return typeof payload.id === 'string'
    && (payload.phase === 'start' || payload.phase === 'end' || payload.phase === 'error')
    && (payload.kind === 'chat' || payload.kind === 'skin' || payload.kind === 'layout')
    && (payload.target_widget_id === null || payload.target_widget_id === undefined || typeof payload.target_widget_id === 'string')
}

interface Options {
  onChange: (view: ActivityView) => void
  setTimer?: (callback: () => void, ms: number) => unknown
  clearTimer?: (handle: unknown) => void
  showAfterMs?: number
  settleMs?: number
  ttlMs?: number
}

export interface ActivityController {
  apply: (payload: DeviceActivityPayload) => void
  /** Esquece tudo (ex.: o socket caiu): a aura não pode ficar acesa sem backend. */
  reset: () => void
  dispose: () => void
}

export function createActivityController({
  onChange,
  setTimer = (callback, ms) => setTimeout(callback, ms),
  clearTimer = handle => clearTimeout(handle as ReturnType<typeof setTimeout>),
  showAfterMs = 250,
  settleMs = 900,
  ttlMs = 20_000,
}: Options): ActivityController {
  const active = new Map<string, { kind: DeviceActivityKind; target: string | null; ttl: unknown }>()
  let view: ActivityView = IDLE_ACTIVITY
  let showTimer: unknown = null
  let settleTimer: unknown = null
  let failed = false

  const emit = (next: ActivityView) => {
    if (next.phase === view.phase && next.kind === view.kind && next.targetWidgetId === view.targetWidgetId) return
    view = next
    onChange(view)
  }

  const dominant = () => {
    let best: { kind: DeviceActivityKind; target: string | null } | null = null
    for (const entry of active.values()) {
      if (!best || PRIORITY[entry.kind] > PRIORITY[best.kind]) best = { kind: entry.kind, target: entry.target }
    }
    return best
  }

  const showWorking = () => {
    const current = dominant()
    if (current) emit({ phase: 'working', kind: current.kind, targetWidgetId: current.target })
  }

  const drop = (id: string) => {
    const entry = active.get(id)
    if (!entry) return false
    clearTimer(entry.ttl)
    active.delete(id)
    return true
  }

  const settle = () => {
    if (showTimer !== null) {
      // Terminou antes de aparecer: a tela nunca chegou a piscar.
      clearTimer(showTimer)
      showTimer = null
      failed = false
      return
    }
    if (view.phase !== 'working') return
    emit({ phase: failed ? 'error' : 'done', kind: view.kind, targetWidgetId: view.targetWidgetId })
    failed = false
    settleTimer = setTimer(() => {
      settleTimer = null
      emit(IDLE_ACTIVITY)
    }, settleMs)
  }

  const finish = (id: string, errored: boolean) => {
    if (!drop(id)) return
    if (errored) failed = true
    if (active.size === 0) settle()
    else if (view.phase === 'working') showWorking()
  }

  return {
    apply(payload) {
      if (payload.phase === 'start') {
        if (settleTimer !== null) {
          clearTimer(settleTimer)
          settleTimer = null
        }
        const ttl = setTimer(() => finish(payload.id, false), ttlMs)
        active.set(payload.id, { kind: payload.kind, target: payload.target_widget_id ?? null, ttl })
        if (view.phase === 'idle') {
          if (showTimer === null) {
            showTimer = setTimer(() => {
              showTimer = null
              if (active.size > 0) showWorking()
            }, showAfterMs)
          }
        } else {
          // A luz ainda está visível (trabalhando ou se despedindo): retoma na hora.
          showWorking()
        }
        return
      }
      finish(payload.id, payload.phase === 'error')
    },
    reset() {
      active.forEach(entry => clearTimer(entry.ttl))
      active.clear()
      if (showTimer !== null) clearTimer(showTimer)
      if (settleTimer !== null) clearTimer(settleTimer)
      showTimer = null
      settleTimer = null
      failed = false
      emit(IDLE_ACTIVITY)
    },
    dispose() {
      active.forEach(entry => clearTimer(entry.ttl))
      active.clear()
      if (showTimer !== null) clearTimer(showTimer)
      if (settleTimer !== null) clearTimer(settleTimer)
      showTimer = null
      settleTimer = null
    },
  }
}
