import type { ConfigUpdatePayload, Widget } from 'shared-types'

export type NavPage = 'dashboard' | 'metrics' | 'skins'

export type AstAnalysis = {
  ast_precheck: boolean
  restricted_python: boolean
}

export type PendingWidget = {
  id: string
  actionName: string
  layoutUpdate: ConfigUpdatePayload
  timestamp: string
  operation?: 'add_widget' | 'update_widget' | 'remove_widget' | 'reorder_widget'
  // campos exclusivos de widgets dinâmicos (ai_dynamic)
  isDynamic?: boolean
  dynamicCode?: string       // Python (ai_dynamic_create)
  dynamicHtml?: string       // HTML (ai_dynamic_html_create)
  dynamicDescription?: string
  astAnalysis?: AstAnalysis
}

export type ChatMessageVariant = 'success' | 'error' | 'info' | 'muted'

export type ChatMessage = {
  role: 'user' | 'model'
  content: string
  isError?: boolean
  variant?: ChatMessageVariant
  type?: 'widget' | 'system'
  widgetName?: string
  pendingId?: string
  sessionBoundary?: boolean  // primeira mensagem de uma sessão restaurada
}

export type OperationLogEntry = {
  operation: string   // 'add_widget' | 'update_widget' | 'remove_widget' | etc.
  summary: string     // texto legível, ex: "Timer adicionado"
  timestamp: string   // ISO string
}

export type WidgetData = Widget

export type QuickAction = { namespace: string; action: string; args: Record<string, unknown> }

export type AgeRange = 'child' | 'teen' | 'adult' | 'elderly'
export type VisualNeeds = 'standard' | 'low_vision' | 'high_contrast'
export type TechFamiliarity = 'low' | 'medium' | 'high'
export type InteractionStyle = 'playful' | 'balanced' | 'minimal'

export interface UserProfile {
  id: string
  name: string
  age_range: AgeRange
  visual_needs: VisualNeeds
  tech_familiarity: TechFamiliarity
  interaction_style: InteractionStyle
  context: string
  notes: string
}

export interface UserProfileState {
  version: number
  active_profile_id: string
  profiles: UserProfile[]
}

export interface UserProfileSocketPayload {
  state: UserProfileState
  active_profile: UserProfile | null
}

export const PLUGINS = [
  { name: 'Timer', color: 'bg-amber-500' },
  { name: 'System', color: 'bg-blue-500' },
  { name: 'Media', color: 'bg-green-500' },
  { name: 'HTTP Monitor', color: 'bg-cyan-500' },
]

export const SUGGESTIONS: { icon: string; text: string; quickAction: QuickAction }[] = [
  { icon: '🎵', text: 'Controle de Mídia', quickAction: { namespace: 'media', action: 'create', args: {} } },
  { icon: '⏱', text: 'Timer de 25 min', quickAction: { namespace: 'timer', action: 'create', args: { mode: 'pomodoro', duration: 1500, label: 'Pomodoro 25min' } } },
  { icon: '📊', text: 'Monitor de CPU', quickAction: { namespace: 'system_stats', action: 'get', args: {} } },
  { icon: '₿', text: 'Preço do Bitcoin', quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd', json_path: 'bitcoin.usd', label: 'Bitcoin', unit: 'USD', interval: 60 } } },
  { icon: '🌡', text: 'Temperatura SP', quickAction: { namespace: 'weather', action: 'get', args: { city: 'São Paulo' } } },
  { icon: '💱', text: 'Cotação do dólar', quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://economia.awesomeapi.com.br/json/last/USD-BRL', json_path: 'USDBRL.bid', label: 'Dólar', unit: 'BRL', interval: 60 } } },
]