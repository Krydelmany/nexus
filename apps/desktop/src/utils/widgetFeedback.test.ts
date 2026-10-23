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

  it('não promete ajuste visual para widgets sem suporte a skins', () => {
    const timer = {
      id: 'timer-1', type: 'timer', label: 'Timer de foco', size: 'large', duration: 600,
    } as Widget

    const feedback = buildWidgetFeedback([timer])

    expect(feedback).toContain('Posso ajustar conteúdo ou tamanho.')
    expect(feedback).not.toContain('ou visual')
  })

  it('informa o tamanho final ao atualizar para tela cheia', () => {
    const fullscreen = { ...studyWidget, size: 'screen' } as Widget

    expect(buildWidgetUpdateFeedback([fullscreen], ['study-1']))
      .toContain('Atualizei “Estudos Data Science” em 4×4 (tela cheia)')
    expect(buildWidgetUpdateFeedback([fullscreen], ['study-1']))
      .toContain('Checklist de estudos com progresso por tópico.')
  })

  it('diz que aplicou o tema, sem a descrição genérica do widget', () => {
    const media = {
      id: 'media-1', type: 'media_player', label: 'Media Player', size: 'large', _skin_html: '<div />',
    } as Widget

    const feedback = buildWidgetUpdateFeedback([media], ['media-1'], 'Skin aplicado', 'updated', 'apply_skin')

    expect(feedback).toContain('Apliquei o tema novo em “Media Player”')
    expect(feedback).not.toContain('Controle de mídia')
    expect(buildWidgetUpdateFeedback([{ ...media, _skin_html: undefined } as Widget], ['media-1'], 'x', 'updated', 'apply_skin'))
      .toContain('Voltou ao visual padrão')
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

  it('guarda para o modelo o registro da decisão humana', () => {
    const pending = [{
      role: 'model',
      content: 'Preparei a remoção do Relógio.',
      type: 'widget',
      pendingId: 'p1',
      modelContent: '[Registro do Nexus — preparado, aguardando a aprovação da pessoa: Widget removido]',
    }] as ChatMessage[]

    const approved = settlePendingFeedback(pending, 'p1', {
      status: 'approved', message: 'Removi o Relógio.',
      modelContent: '[Registro do Nexus — aprovado pela pessoa e aplicado: Widget removido]',
    })
    const rejected = settlePendingFeedback(pending, 'p1', {
      status: 'rejected', actionName: 'Remover Relógio',
      modelContent: '[Registro do Nexus — recusado pela pessoa — nada disso foi aplicado: Widget removido]',
    })
    const discarded = settlePendingFeedback(pending, 'p1', { status: 'discarded', message: 'O painel mudou.' })

    expect(approved[0].modelContent).toContain('aprovado pela pessoa')
    expect(rejected[0].modelContent).toContain('recusado pela pessoa')
    expect(discarded[0].modelContent).toBeUndefined()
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

  it('distingue proposta descartada de uma rejeição humana', () => {
    const pending = [{
      role: 'model',
      content: 'Preparei uma alteração.',
      type: 'widget',
      pendingId: 'p1',
      widgetName: 'Atualizar widget',
    }] as ChatMessage[]

    const settled = settlePendingFeedback(pending, 'p1', {
      status: 'discarded',
      message: 'O painel mudou desde a proposta.',
    })

    expect(settled[0]).toMatchObject({
      content: 'O painel mudou desde a proposta.',
      variant: 'warning',
    })
    expect(settled[0].pendingId).toBeUndefined()
  })
})
