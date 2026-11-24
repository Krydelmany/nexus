import type { ConfigUpdatePayload, LayoutRenderAckPayload } from 'shared-types'

export type RafFn = (callback: FrameRequestCallback) => number
export type CancelRafFn = (id: number) => void

/** Valida e extrai os metadados de rastreamento enviados pelo Core em config_update. */
export function extractRenderAckPayload(
  payload: ConfigUpdatePayload | null | undefined,
): LayoutRenderAckPayload | null {
  if (!payload || typeof payload.trace_id !== 'string') return null
  const traceId = payload.trace_id.trim()
  if (!traceId || traceId.length > 64) return null
  if (
    typeof payload.t_server_emit_ms !== 'number'
    || !Number.isFinite(payload.t_server_emit_ms)
    || payload.t_server_emit_ms < 0
  ) {
    return null
  }
  return {
    trace_id: traceId,
    t_server_emit_ms: payload.t_server_emit_ms,
  }
}

/**
 * Aguarda dois animation frames consecutivos (commit do React + paint na tela)
 * antes de confirmar a renderização ao Core. Devolve função de cancelamento.
 */
export function scheduleRenderAck(
  ack: LayoutRenderAckPayload,
  onReady: (payload: LayoutRenderAckPayload) => void,
  raf: RafFn = cb => window.requestAnimationFrame(cb),
  cancelRaf: CancelRafFn = id => window.cancelAnimationFrame(id),
): () => void {
  let cancelled = false
  let secondFrameId: number | null = null

  const firstFrameId = raf(() => {
    if (cancelled) return
    secondFrameId = raf(() => {
      if (cancelled) return
      onReady(ack)
    })
  })

  return () => {
    cancelled = true
    cancelRaf(firstFrameId)
    if (secondFrameId !== null) {
      cancelRaf(secondFrameId)
    }
  }
}
