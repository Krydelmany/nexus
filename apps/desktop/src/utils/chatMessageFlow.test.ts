import { describe, expect, it } from 'vitest'
import type { ChatMessage } from '../types/desktop'
import { buildDisplayMessages, messageIdentity, selectEnteringMessageIdentities } from './chatMessageFlow'

describe('chat message flow', () => {
  it('keeps the streaming and final message identity stable', () => {
    const history: ChatMessage[] = [{ id: 'stream-1', role: 'model', content: 'Resposta' }]
    const streaming = buildDisplayMessages([], 'Resposta', 'stream-1')
    const final = buildDisplayMessages(history, null, null)

    expect(messageIdentity(streaming[0])).toBe('stream-1')
    expect(messageIdentity(streaming[0])).toBe(messageIdentity(final[0]))
  })

  it('lets the restored history settle without replaying on a remount', () => {
    const identities = ['user|2026-09-01T10:00:00.000Z|Olá', 'model||2026-09-01T10:00:01.000Z|Oi']

    const firstMount = selectEnteringMessageIdentities(identities, new Set(), false)
    expect(firstMount.entering.size).toBe(0)

    const remount = selectEnteringMessageIdentities(identities, firstMount.seen, true)
    expect(remount.entering.size).toBe(0)
  })

  it('animates only messages that arrive after the first commit', () => {
    const initial = selectEnteringMessageIdentities(['a', 'b'], new Set(), false)
    const afterSend = selectEnteringMessageIdentities(['a', 'b', 'c'], initial.seen, true)

    expect([...afterSend.entering]).toEqual(['c'])
  })

  it('does not treat the streaming handoff as a new message', () => {
    const streaming = selectEnteringMessageIdentities(['a', 'stream-1'], new Set(), true)
    expect([...streaming.entering]).toEqual(['a', 'stream-1'])

    const handoff = selectEnteringMessageIdentities(['a', 'stream-1'], streaming.seen, true)
    expect(handoff.entering.size).toBe(0)
  })
})