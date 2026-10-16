import { pluralize } from './metricsFormatters'
import type { MetricsData } from './metricsTypes'

export interface HealthSummary {
  tone: 'good' | 'attention'
  title: string
  detail: string
}

/** Um resumo em linguagem comum: o que está bem e, se houver, o que merece atenção. */
export function healthSummary(data: MetricsData): HealthSummary {
  const issues: string[] = []

  const aiErrors = data.llm?.errors ?? 0
  if (aiErrors > 0) issues.push(pluralize(aiErrors, 'pedido à IA falhou', 'pedidos à IA falharam'))

  const directErrors = data.fast_path?.errors ?? 0
  if (directErrors > 0) issues.push(pluralize(directErrors, 'comando no dispositivo falhou', 'comandos no dispositivo falharam'))

  const apiFailures = (data.api_health?.by_domain ?? []).reduce((total, domain) => total + domain.fail, 0)
  if (apiFailures > 0) issues.push(pluralize(apiFailures, 'consulta externa falhou', 'consultas externas falharam'))

  if ((data.tick?.error_rate ?? 0) > 0) issues.push('houve erros nos ciclos do sistema')

  if (issues.length === 0) {
    return { tone: 'good', title: 'Tudo funcionando bem', detail: 'Nenhuma falha nesta janela de atividade.' }
  }
  return {
    tone: 'attention',
    title: issues.length === 1 ? 'Um ponto pede atenção' : 'Alguns pontos pedem atenção',
    detail: `${issues[0].charAt(0).toUpperCase()}${issues[0].slice(1)}${issues.slice(1).map(issue => `, ${issue}`).join('')}.`,
  }
}

export function formatCount(value: number): string {
  return value.toLocaleString('pt-BR')
}
