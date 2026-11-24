import { describe, expect, it, vi } from 'vitest'
import type { ConfigUpdatePayload } from 'shared-types'
import { extractRenderAckPayload, scheduleRenderAck } from './layoutRenderAck'

function makePayload(overrides: Partial<ConfigUpdatePayload> = {}): ConfigUpdatePayload {
  return {
    version: '1.0',
    layout: { columns: 2, widgets: [] },
    ...overrides,
  }
}

describe('extractRenderAckPayload', () => {
  it('returns null when trace metadata is absent or invalid', () => {
    expect(extractRenderAckPayload(null)).toBeNull()
    expect(extractRenderAckPayload(makePayload())).toBeNull()
    expect(extractRenderAckPayload(makePayload({ trace_id: '   ', t_server_emit_ms: 10 }))).toBeNull()
    expect(extractRenderAckPayload(makePayload({ trace_id: 'abc', t_server_emit_ms: -1 }))).toBeNull()
    expect(extractRenderAckPayload(makePayload({ trace_id: 'abc', t_server_emit_ms: Number.NaN }))).toBeNull()
  })

  it('extracts trimmed trace_id and monotonic server timestamp', () => {
    expect(extractRenderAckPayload(makePayload({ trace_id: '  trace-1  ', t_server_emit_ms: 1234.5 }))).toEqual({
      trace_id: 'trace-1',
      t_server_emit_ms: 1234.5,
    })
  })
})

describe('scheduleRenderAck', () => {
  it('waits for two animation frames before firing the ACK callback', () => {
    const queue: Array<{ id: number; cb: FrameRequestCallback }> = []
    let nextId = 1
    const raf = (cb: FrameRequestCallback) => {
      const id = nextId++
      queue.push({ id, cb })
      return id
    }
    const cancelRaf = vi.fn()
    const onReady = vi.fn()
    const ack = { trace_id: 'trace-2', t_server_emit_ms: 500.25 }

    scheduleRenderAck(ack, onReady, raf, cancelRaf)

    expect(queue).toHaveLength(1)
    expect(onReady).not.toHaveBeenCalled()

    // First frame schedules second frame, does not emit yet.
    queue.shift()!.cb(16)
    expect(queue).toHaveLength(1)
    expect(onReady).not.toHaveBeenCalled()

    // Second frame confirms paint completed.
    queue.shift()!.cb(32)
    expect(onReady).toHaveBeenCalledTimes(1)
    expect(onReady).toHaveBeenCalledWith(ack)
  })

  it('cancels pending frames cleanly before emission', () => {
    const queue: Array<{ id: number; cb: FrameRequestCallback }> = []
    let nextId = 1
    const raf = (cb: FrameRequestCallback) => {
      const id = nextId++
      queue.push({ id, cb })
      return id
    }
    const cancelRaf = vi.fn()
    const onReady = vi.fn()
    const ack = { trace_id: 'trace-3', t_server_emit_ms: 900 }

    const cancel = scheduleRenderAck(ack, onReady, raf, cancelRaf)
    queue.shift()!.cb(16)
    cancel()
    queue.shift()!.cb(32)

    expect(cancelRaf).toHaveBeenCalledWith(1)
    expect(cancelRaf).toHaveBeenCalledWith(2)
    expect(onReady).not.toHaveBeenCalled()
  })
})
