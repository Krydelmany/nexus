import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import type { ChatMessage } from '../types/desktop'
import { buildWidgetFeedback, buildWidgetUpdateFeedback, settlePendingFeedback } from './widgetFeedback'

const studyWidget = {
  id: 'study-1',
  type: 'html',
  label: 'Estudos Data Science',
  size: 'large',
  html: '<div />',
  _dynamic_description: 'Checklist de estudos com progresso por tópico',
} as Widget

describe('widget feedback', () => {
  it('descreve finalidade, tamanho e possibilidade de ajuste após criar', () => {
    const feedback = buildWidgetFeedback([studyWidget])

    expect(feedback).toContain('Criei “Estudos Data Science” em 2×2')
    expect(feedback).toContain('Checklist de estudos com progresso por tópico.')
    expect(feedback).toContain('ajustar conteúdo, tamanho ou visual')
  })

  it('usa linguagem de preparação quando ainda depende de aprovação', () => {
    expect(buildWidgetFeedback([studyWidget], 'pending')).toContain('Preparei “Estudos Data Science”')
  })

  it('informa o tamanho final ao atualizar para tela cheia', () => {
    const fullscreen = { ...studyWidget, size: 'screen' } as Widget

    expect(buildWidgetUpdateFeedback([fullscreen], ['study-1']))
      .toContain('Atualizei “Estudos Data Science” em 4×4 (tela cheia)')
    expect(buildWidgetUpdateFeedback([fullscreen], ['study-1']))
      .toContain('Checklist de estudos com progresso por tópico.')
  })

  it('não afirma que uma atualização pendente já foi aplicada', () => {
    const fullscreen = { ...studyWidget, size: 'screen' } as Widget

    expect(buildWidgetUpdateFeedback([fullscreen], ['study-1'], 'Widget atualizado.', 'pending'))
      .toContain('Preparei a atualização de “Estudos Data Science”')
  })

  it('troca a linguagem pendente por confirmação somente após aprovação', () => {
    const pending = [{
      role: 'model',
      content: 'Preparei “Estudos Data Science” em 2×2.',
      type: 'widget',
      pendingId: 'p1',
      widgetName: 'Adicionar Estudos Data Science',
    }] as ChatMessage[]

    const settled = settlePendingFeedback(pending, 'p1', {
      status: 'approved',
      message: 'Criei “Estudos Data Science” em 2×2.',
    })

    expect(settled[0].content).toBe('Criei “Estudos Data Science” em 2×2.')
    expect(settled[0].pendingId).toBeUndefined()
    expect(settled[0].type).toBe('widget')
  })

  it('não transforma ação rejeitada em card de sucesso', () => {
    const pending = [{
      role: 'model',
      content: 'Preparei uma alteração.',
      type: 'widget',
      pendingId: 'p1',
      widgetName: 'Atualizar widget',
    }] as ChatMessage[]

    const settled = settlePendingFeedback(pending, 'p1', {
      status: 'rejected',
      actionName: 'Atualizar widget',
    })

    expect(settled[0]).toMatchObject({
      content: 'Ação cancelada: Atualizar widget',
      variant: 'muted',
    })
    expect(settled[0].pendingId).toBeUndefined()
    expect(settled[0].type).toBeUndefined()
    expect(settled[0].widgetName).toBeUndefined()
  })
})
