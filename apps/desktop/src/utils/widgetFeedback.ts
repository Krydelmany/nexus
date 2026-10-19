import { DEFAULT_WIDGET_SIZE } from 'shared-types'
import type { Widget, WidgetSize } from 'shared-types'
import type { ChatMessage } from '../types/desktop'

const SIZE_FOOTPRINT: Record<WidgetSize, string> = {
  small: '1×1',
  medium: '2×1',
  wide: '3×1',
  full: '4×1',
  tall: '1×2',
  large: '2×2',
  big: '3×2',
  banner: '4×2',
  column: '1×3',
  portrait: '2×3',
  hero: '4×3',
  screen: '4×4 (tela cheia)',
}

type FeedbackWidget = Widget & {
  _dynamic_description?: string
  city?: string
  buttons?: unknown[]
  title?: string
  time?: string
  work_duration?: number
  short_break_duration?: number
  total_sessions?: number
}

function widgetSize(widget: Widget): WidgetSize {
  return widget.size ?? DEFAULT_WIDGET_SIZE[widget.type]
}

function footprint(widget: Widget): string {
  return SIZE_FOOTPRINT[widgetSize(widget)]
}

function sentence(text: string): string {
  const normalized = text.replace(/\s+/g, ' ').trim()
  if (!normalized) return ''
  const concise = normalized.length > 160
    ? `${normalized.slice(0, 157).trimEnd()}…`
    : normalized
  return /[.!?…]$/.test(concise) ? concise : `${concise}.`
}

function formatDuration(totalSeconds: number | undefined): string | null {
  if (!totalSeconds || totalSeconds <= 0) return null
  if (totalSeconds % 3600 === 0) return `${totalSeconds / 3600}h`
  if (totalSeconds % 60 === 0) return `${totalSeconds / 60} min`
  return `${totalSeconds}s`
}

function describeWidget(widget: Widget): string {
  const w = widget as FeedbackWidget
  if (w._dynamic_description) return sentence(w._dynamic_description)

  switch (w.type) {
    case 'timer': {
      const duration = formatDuration(w.duration)
      return duration ? `Contagem regressiva de ${duration}.` : 'Contagem regressiva pronta para uso.'
    }
    case 'pomodoro': {
      const focus = formatDuration(w.work_duration)
      const pause = formatDuration(w.short_break_duration)
      const sessions = w.total_sessions
      if (focus && pause && sessions) {
        return `Pomodoro de ${focus} de foco e ${pause} de pausa, em ${sessions} sessões.`
      }
      return 'Ciclos de foco e pausa com acompanhamento das sessões.'
    }
    case 'reminder':
      return `Lembrete diário${w.time ? ` para ${w.time}` : ''}${w.title ? `: ${w.title}` : ''}.`
    case 'weather':
      return `Temperatura e previsão${w.city ? ` de ${w.city}` : ''}.`
    case 'media_player':
      return 'Controle de mídia com reprodução, navegação, progresso e volume.'
    case 'system_monitor':
      return 'Monitoramento de CPU, memória e atividade do sistema.'
    case 'button_grid': {
      const count = w.buttons?.length ?? 0
      return count > 0 ? `Deck com ${count} ${count === 1 ? 'atalho' : 'atalhos'} funcionais.` : 'Deck de atalhos funcionais.'
    }
    case 'stat':
      return 'Indicador atualizado automaticamente.'
    case 'slider':
      return 'Controle ajustável diretamente pelo painel.'
    case 'text':
      return 'Informação de consulta rápida no painel.'
    case 'button':
      return 'Atalho acionável diretamente pela tela.'
    case 'html':
      return 'Widget visual personalizado.'
    case 'clock':
      return `Relógio${w.timezone ? ` (${w.timezone})` : ''} com hora e data.`
    case 'stopwatch':
      return 'Cronômetro com iniciar, pausar, voltas e zerar.'
    case 'battery':
      return w.present === false
        ? 'Estado da bateria (host sem bateria).'
        : 'Nível da bateria, carregamento e tempo restante.'
    case 'action_panel':
      return 'Botões de um plugin com o LED espelhado na tela.'
  }
}

function supportsVisualAdjustment(widget: Widget): boolean {
  return ['html', 'media_player', 'system_monitor', 'button_grid'].includes(widget.type)
}

function adjustmentOffer(widgets: Widget[]): string {
  return widgets.every(supportsVisualAdjustment)
    ? 'Posso ajustar conteúdo, tamanho ou visual.'
    : 'Posso ajustar conteúdo ou tamanho.'
}

export function buildWidgetFeedback(
  widgets: Widget[],
  state: 'created' | 'pending' = 'created',
): string {
  const verb = state === 'pending' ? 'Preparei' : 'Criei'
  if (widgets.length > 1) {
    const items = widgets
      .map(widget => `“${widget.label || widget.type}” (${footprint(widget)})`)
      .join(', ')
    return `${verb} ${widgets.length} widgets: ${items}. ${adjustmentOffer(widgets)}`
  }

  const widget = widgets[0]
  if (!widget) return state === 'pending' ? 'Preparei a alteração para sua revisão.' : 'Alteração aplicada ao painel.'
  return `${verb} “${widget.label || widget.type}” em ${footprint(widget)}. ${describeWidget(widget)} ${adjustmentOffer([widget])}`
}

export function buildWidgetUpdateFeedback(
  widgets: Widget[],
  changedWidgetIds: string[] = [],
  fallback = 'Widget atualizado.',
  state: 'updated' | 'pending' = 'updated',
  operation?: string,
): string {
  const changed = changedWidgetIds
    .map(id => widgets.find(widget => widget.id === id))
    .filter((widget): widget is Widget => Boolean(widget))

  // A descrição genérica do widget escondia que o pedido era um tema.
  if (operation === 'apply_skin' && changed.length === 1) {
    const widget = changed[0]
    const name = `“${widget.label || widget.type}”`
    const hasSkin = '_skin_html' in widget && Boolean(widget._skin_html)
    if (!hasSkin) return state === 'pending' ? `Preparei a volta de ${name} ao visual padrão.` : `Tirei o tema de ${name}. Voltou ao visual padrão.`
    return state === 'pending'
      ? `Preparei o tema novo de ${name}.`
      : `Apliquei o tema novo em ${name}. Posso ajustar o tema ou voltar ao visual padrão.`
  }

  if (changed.length === 1) {
    const widget = changed[0]
    const verb = state === 'pending' ? 'Preparei a atualização de' : 'Atualizei'
    return `${verb} “${widget.label || widget.type}” em ${footprint(widget)}. ${describeWidget(widget)} ${adjustmentOffer([widget])}`
  }
  if (changed.length > 1) {
    const items = changed.map(widget => `“${widget.label || widget.type}” (${footprint(widget)})`).join(', ')
    return state === 'pending'
      ? `Preparei a atualização de ${changed.length} widgets: ${items}.`
      : `Atualizei ${changed.length} widgets: ${items}.`
  }
  return fallback
}

// `modelContent`: o registro que o modelo lê no próximo turno (aprovado ou recusado).
type PendingOutcome =
  | { status: 'approved'; message: string; modelContent?: string }
  | { status: 'rejected'; actionName: string; modelContent?: string }
  | { status: 'discarded'; message: string }

/**
 * Atualiza a própria bolha pendente depois da decisão. Sem isto, remover o item
 * de pendingActions fazia uma rejeição ou falha parecer um sucesso com ✓.
 */
export function settlePendingFeedback(
  messages: ChatMessage[],
  pendingId: string,
  outcome: PendingOutcome,
): ChatMessage[] {
  return messages.map(message => {
    if (message.pendingId !== pendingId) return message

    const settled = { ...message }
    delete settled.pendingId
    delete settled.layoutUpdate
    delete settled.operation
    delete settled.modelContent
    if (outcome.status !== 'discarded' && outcome.modelContent) settled.modelContent = outcome.modelContent

    if (outcome.status === 'approved') {
      settled.content = outcome.message
      return settled
    }

    if (outcome.status === 'rejected') {
      settled.content = `Ação cancelada: ${outcome.actionName}`
      settled.variant = 'muted'
    } else {
      settled.content = outcome.message
      settled.variant = 'warning'
    }
    delete settled.type
    delete settled.widgetName
    delete settled.gridPreview
    return settled
  })
}
