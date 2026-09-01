import { describe, expect, it } from 'vitest'
import type { ChatMessage } from '../../types/desktop'
import { getLatestNexusLogoMessageIndex } from './nexusLogoVisibility'

describe('getLatestNexusLogoMessageIndex', () => {
  it('keeps the logo only on the first Nexus response after the latest user request', () => {
    const messages: ChatMessage[] = [
      { role: 'user', content: 'Primeira solicitação' },
      { role: 'model', content: 'Primeira resposta' },
      { role: 'user', content: 'Última solicitação' },
      { role: 'model', content: 'Preparando o widget' },
      { role: 'model', content: 'Widget pronto' },
    ]

    expect(getLatestNexusLogoMessageIndex(messages)).toBe(3)
  })

  it('identifies a prepared Nexus reply created by a quick action after clearing chat', () => {
    const messages: ChatMessage[] = [
      { role: 'model', content: 'Pronto, adicionei Clima em São Paulo ao dispositivo.' },
    ]

    expect(getLatestNexusLogoMessageIndex(messages)).toBe(0)
  })
})
