const EVENT_TYPE_LABELS: Record<string, string> = {
  llm_call: 'IA',
  llm_retry: 'Nova tentativa',
  user_action: 'Device',
  tick_cycle: 'Tick',
  api_health: 'API',
  layout_applied: 'Layout aplicado',
  layout_change: 'Layout',
  widget_approved: 'Aprovação',
  widget_rejected: 'Rejeição',
}

const OPERATION_LABELS: Record<string, string> = {
  add_widget: 'widget adicionado',
  remove_widget: 'widget removido',
  resize_widget: 'widget redimensionado',
  move_widget: 'widget movido',
  apply_skin: 'skin aplicada',
  change_columns: 'grade alterada',
  rollback: 'operação desfeita',
  redo: 'operação refeita',
}

export function formatTime(value: unknown): string {
  if (typeof value !== 'string' || !value) return 'Sem dados'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString('pt-BR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function formatPercent(value: number): string {
  const percentage = value * 100
  const text = Number.isInteger(percentage) ? percentage.toFixed(0) : percentage.toFixed(1)
  return `${text.replace('.', ',')}%`
}

export function pluralize(count: number, singular: string, plural: string): string {
  return `${count} ${count === 1 ? singular : plural}`
}

export function eventTypeLabel(type: unknown): string {
  if (typeof type !== 'string' || !type) return 'Evento'
  return EVENT_TYPE_LABELS[type] ?? type.replaceAll('_', ' ')
}

function numberValue(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function arrayLength(value: unknown): number | null {
  return Array.isArray(value) ? value.length : null
}

function domainFromUrl(value: unknown): string | null {
  if (typeof value !== 'string') return null
  try {
    return new URL(value).hostname
  } catch {
    return value || null
  }
}

export function summarizeEvent(event: Record<string, unknown>): string {
  switch (event.type) {
    case 'llm_call': {
      if (event.error) return 'Chamada de IA encerrada com erro'
      const model = typeof event.model === 'string' ? event.model : 'modelo não informado'
      const duration = numberValue(event.t_total_ms)
      return duration === null ? `Chamada concluída · ${model}` : `Chamada concluída · ${model} · ${duration} ms`
    }
    case 'llm_retry':
      return 'Nova tentativa de geração solicitada'
    case 'user_action': {
      const command = typeof event.command === 'string' ? event.command : 'comando não informado'
      const duration = numberValue(event.t_response_ms)
      return duration === null ? `Ação executada · ${command}` : `Ação executada · ${command} · ${duration} ms`
    }
    case 'tick_cycle': {
      const cycles = numberValue(event.cycles) ?? arrayLength(event.durations_ms) ?? 1
      return `${pluralize(cycles, 'ciclo', 'ciclos')} processados`
    }
    case 'api_health': {
      const domain = domainFromUrl(event.url) ?? 'serviço externo'
      const status = event.success === false ? 'falha' : 'respondeu'
      const duration = numberValue(event.t_response_ms)
      return duration === null ? `${domain} · ${status}` : `${domain} · ${status} em ${duration} ms`
    }
    case 'layout_applied': {
      const count = numberValue(event.widget_count)
      return count === null ? 'Layout enviado ao device' : `Layout enviado · ${pluralize(count, 'widget', 'widgets')}`
    }
    case 'layout_change': {
      const operation = typeof event.operation === 'string'
        ? OPERATION_LABELS[event.operation] ?? event.operation.replaceAll('_', ' ')
        : 'alteração registrada'
      const count = arrayLength(event.widgets)
      return count === null
        ? `Layout atualizado · ${operation}`
        : `Layout atualizado · ${operation} · ${pluralize(count, 'widget', 'widgets')} no estado`
    }
    case 'widget_approved':
      return 'Ação de widget aprovada'
    case 'widget_rejected':
      return 'Ação de widget rejeitada'
    default: {
      const scalar = Object.entries(event)
        .filter(([key, value]) => key !== 'type' && key !== 'ts' && ['string', 'number', 'boolean'].includes(typeof value))
        .slice(0, 2)
        .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${String(value)}`)
      return scalar.length > 0 ? scalar.join(' · ') : 'Evento registrado; detalhes disponíveis'
    }
  }
}
