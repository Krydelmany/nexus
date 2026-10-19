import type { ConfigUpdatePayload, Widget } from 'shared-types'

export type NavPage = 'dashboard' | 'plugins' | 'metrics' | 'widgets' | 'settings' | 'support' | 'logs'

export type AstAnalysis = {
  ast_precheck: boolean
  restricted_python: boolean
}

export type PendingWidget = {
  id: string
  actionName: string
  successMessage: string
  layoutUpdate: ConfigUpdatePayload
  timestamp: string
  operation?: 'add_widget' | 'update_widget' | 'remove_widget' | 'reorder_widget'
  // O que o modelo lê no próximo turno depois da decisão humana.
  historyEntryApproved?: string
  historyEntryRejected?: string
  // campos exclusivos de widgets dinâmicos (ai_dynamic)
  isDynamic?: boolean
  dynamicCode?: string       // Python (ai_dynamic_create)
  dynamicHtml?: string       // HTML (ai_dynamic_html_create)
  dynamicDescription?: string
  astAnalysis?: AstAnalysis
}

export type ChatMessageVariant = 'success' | 'error' | 'warning' | 'info' | 'muted'

export type ChatMessage = {
  id?: string
  timestamp?: string
  role: 'user' | 'model'
  content: string
  // O que volta ao modelo no lugar de `content`: a resposta + o registro do que
  // o Nexus realmente fez naquele turno (vem do backend em `history_entry`).
  modelContent?: string
  isError?: boolean
  // Notas operacionais continuam visíveis e persistidas, mas não são reenviadas
  // como uma fala do assistente na próxima chamada ao modelo.
  includeInModel?: boolean
  variant?: ChatMessageVariant
  type?: 'widget' | 'system'
  widgetName?: string
  pendingId?: string
  sessionBoundary?: boolean  // primeira mensagem de uma sessão restaurada
  recap?: string[]  // o que mudou na sessão anterior (só no bloco de abertura restaurado)
  layoutUpdate?: ConfigUpdatePayload
  operation?: 'add_widget' | 'update_widget' | 'remove_widget' | 'reorder_widget'
  gridPreview?: {
    columns: number
    widgets: Widget[]
    highlightRed?: { x: number, y: number, w: number, h: number }[]
    highlightGreen?: { x: number, y: number, w: number, h: number }[]
  }
}

export type OperationLogEntry = {
  operation: string   // 'add_widget' | 'update_widget' | 'remove_widget' | etc.
  summary: string     // texto legível, ex: "Timer adicionado"
  timestamp: string   // ISO string
}

export type WidgetData = Widget

export type QuickAction = { namespace: string; action: string; args: Record<string, unknown> }

// Resultado devolvido por handleQuickAction/removeWidget — permite que superfícies
// fora do chat (ex: galeria de widgets) mostrem feedback in-place do que aconteceu.
export type QuickActionResult = {
  status: 'success' | 'duplicate' | 'error'
  message?: string
  widgetId?: string
}

// Resultado de clearAllWidgets: o controller confirma em duas etapas (primeiro
// clique arma, segundo executa), mas o WidgetStudio confirma por conta própria e
// precisa executar direto — sem um segundo gate que engoliria a ação.
export type ClearAllWidgetsResult =
  | { status: 'armed' }
  | { status: 'cleared' }
  | { status: 'error'; message: string }

export type AgeRange = 'child' | 'teen' | 'adult' | 'elderly'
export type VisualNeeds = 'standard' | 'low_vision' | 'high_contrast'
export type TechFamiliarity = 'low' | 'medium' | 'high'
export type InteractionStyle = 'playful' | 'balanced' | 'minimal'

export interface UserProfile {
  id: string
  first_name: string
  last_name: string
  birthdate: string
  // Derivado no backend a partir de first_name/last_name — mantido no contrato
  // porque device, chat e prompt já consomem o nome completo montado.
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

// `icon` é uma chave semântica resolvida em SUGGESTION_ICONS (ChatPanel.tsx).
// Cobertura: TODOS os widgets pré-prontos que dispensam o LLM têm um chip aqui
// (só ai_dynamic fica de fora — precisa do LLM gerar o HTML).
export const SUGGESTIONS: { icon: string; text: string; quickAction: QuickAction }[] = [
  { icon: 'media', text: 'Controle de Mídia', quickAction: { namespace: 'media', action: 'create', args: {} } },
  // Timer ≠ Pomodoro: pomodoro tem widget próprio (chip abaixo) — nunca nomear timer assim
  { icon: 'timer', text: 'Timer de 25 min', quickAction: { namespace: 'timer', action: 'create', args: { duration: 1500, label: 'Timer 25 min' } } },
  { icon: 'pomodoro', text: 'Pomodoro completo', quickAction: { namespace: 'pomodoro', action: 'create', args: {} } },
  { icon: 'cpu', text: 'Monitor de CPU', quickAction: { namespace: 'system_stats', action: 'get', args: {} } },
  { icon: 'bitcoin', text: 'Preço do Bitcoin', quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd', json_path: 'bitcoin.usd', label: 'Bitcoin', unit: 'USD', interval: 60 } } },
  { icon: 'weather', text: 'Temperatura SP', quickAction: { namespace: 'weather', action: 'get', args: { city: 'São Paulo' } } },
  { icon: 'dollar', text: 'Cotação do dólar', quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://economia.awesomeapi.com.br/json/last/USD-BRL', json_path: 'USDBRL.bid', label: 'Dólar', unit: 'BRL', interval: 60 } } },
  { icon: 'reminder', text: 'Lembrete de água', quickAction: { namespace: 'reminder', action: 'create', args: { title: 'Beber água', time: '15:00' } } },
  // Exemplo de deck combinando NAMESPACES DISTINTOS (media + system) — isso é o
  // que um deck faz que um widget rico não faz (ao contrário de um deck só de
  // botões de mídia, redundante com os botões já embutidos no media_player).
  // 'ana-pro' é um perfil seed garantido (user_profile_store.py) — funciona sem
  // depender de nenhum perfil customizado que o usuário tenha criado.
  { icon: 'deck', text: 'Modo Foco', quickAction: { namespace: 'controls', action: 'deck_create', args: { label: 'Modo Foco', columns: 3, buttons: [
    { label: 'Pausar mídia', command: 'media.play_pause', icon: '⏸️' },
    { label: 'Perfil Foco', command: 'system.set_profile', args: { profile: 'ana-pro' }, icon: '🎯' },
    { label: 'Restaurar Perfil', command: 'system.set_profile', args: { profile: 'default' }, icon: '🔄' },
  ] } } },
]
