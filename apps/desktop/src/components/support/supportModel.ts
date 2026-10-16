import type { ActivityEvent } from '../activity/activityApi'
import { describeEvent } from '../activity/activityModel'
import type { ProviderSettings } from '../settings/providerApi'

export const GITHUB_URL = 'https://github.com/Krydelmany/nexus'
export const ISSUES_URL = `${GITHUB_URL}/issues/new`

export interface DiagnosticInput {
  connected: boolean
  deviceConnected: boolean
  /** null = ainda não se sabe (carregando ou Core fora do ar). */
  provider: { label: string; model: string; available: boolean } | null
  themeKey: string
  profileName?: string | null
  /** Os problemas mais recentes do diário de atividade (avisos e erros). */
  problems: readonly ActivityEvent[]
  now: Date
}

const MAX_PROBLEMS = 5

/** O provedor de IA ativo, no formato que a tela e o diagnóstico usam. */
export function describeProvider(settings: ProviderSettings | null): DiagnosticInput['provider'] {
  if (!settings) return null
  const active = settings.providers.find(item => item.id === settings.current)
  return {
    label: settings.currentLabel,
    model: settings.currentModelLabel || settings.currentModel,
    available: active?.available ?? true,
  }
}

/**
 * Texto para colar num relato de problema: o estado das três pontas (Core, dispositivo, IA),
 * o tema e os últimos avisos. Sem prompts, sem chaves, sem conteúdo de widgets.
 */
export function buildDiagnostic(input: DiagnosticInput): string {
  const { connected, deviceConnected, provider, themeKey, profileName, problems, now } = input
  const lines = [
    `Nexus — diagnóstico (${now.toLocaleString('pt-BR')})`,
    `Nexus Core: ${connected ? 'conectado' : 'desconectado'}`,
    `Dispositivo: ${deviceConnected ? 'conectado' : 'não conectado'}`,
    `Provedor de IA: ${
      provider
        ? `${provider.label}${provider.model ? ` · ${provider.model}` : ''}${provider.available ? '' : ' (sem chave de API)'}`
        : 'indisponível'
    }`,
    `Tema do desktop: ${themeKey}`,
  ]
  if (profileName) lines.push(`Perfil ativo: ${profileName}`)

  const recent = problems.slice(0, MAX_PROBLEMS)
  lines.push('', recent.length > 0 ? `Últimos problemas (${recent.length}):` : 'Nenhum problema recente registrado.')
  for (const event of recent) lines.push(`- ${describeEvent(event)}`)
  return lines.join('\n')
}

/** Link para abrir uma issue já com o diagnóstico no corpo (URL curta: o GitHub limita o tamanho). */
export function issueUrl(diagnostic: string): string {
  const limit = 1_500
  const body = `**O que aconteceu?**\n\n\n---\n\`\`\`\n${diagnostic.slice(0, limit)}\n\`\`\``
  return `${ISSUES_URL}?${new URLSearchParams({ body })}`
}
