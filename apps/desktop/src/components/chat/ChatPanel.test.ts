import { describe, expect, it } from 'vitest'
import type { ChatMessage } from '../../types/desktop'
import { buildDisplayMessages } from '../../utils/chatMessageFlow'


describe('streaming message handoff', () => {
  it('keeps the same message identity when streaming becomes final', () => {
    const history: ChatMessage[] = [{ role: 'user', content: 'Olá' }]
    const during = buildDisplayMessages(history, 'Resposta', 'stream-1')
    const after = buildDisplayMessages(
      [...history, { id: 'stream-1', role: 'model', content: 'Resposta' }],
      null,
      null,
    )

    expect(during.at(-1)).toMatchObject({ id: 'stream-1', isStreaming: true })
    expect(after.at(-1)).toMatchObject({ id: 'stream-1' })
    expect(after.at(-1)?.isStreaming).toBeUndefined()
  })
})
