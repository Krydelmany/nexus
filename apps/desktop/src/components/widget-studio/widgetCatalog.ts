import { WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { Widget, WidgetSize, WidgetType } from 'shared-types'
import type { QuickAction } from '../../types/desktop'

export type WidgetCatalogGroup = 'essentials' | 'data' | 'controls'

export interface WidgetCatalogItem {
  key: string
  name: string
  description: string
  quickAction: QuickAction
  sizes: WidgetSize[]
  preview: Widget
  singleton: boolean
  group: WidgetCatalogGroup
  match: (widget: Widget) => boolean
  /**
   * Sinônimos em linguagem de leigo para a busca ("música", "foco", "tempo").
   * Nome + descrição sozinhos são técnicos demais para quem não conhece os termos.
   */
  keywords: string[]
}

export const CATALOG_GROUP_META: Record<WidgetCatalogGroup, { label: string; hint: string }> = {
  essentials: { label: 'Essenciais', hint: 'Tempo e sistema, a base do dia a dia' },
  data: { label: 'Ambiente & Dados', hint: 'Clima e indicadores ao vivo' },
  controls: { label: 'Controles', hint: 'Ações e atalhos no device' },
}

// Conjunto amplo de presets: base de itens flexíveis e fallback para widgets
// sem entrada no catálogo (ex: HTML gerado pela IA).
export const WIDGET_SIZE_OPTIONS: WidgetSize[] = [
  'small', 'medium', 'wide', 'full',
  'tall', 'large', 'big', 'banner',
  'column', 'portrait', 'hero', 'screen',
]

// Nomes exibidos na UI. As chaves continuam em inglês (invariante do repo) —
// só o rótulo visível ao usuário é pt-BR.
export const WIDGET_SIZE_LABELS: Record<WidgetSize, string> = {
  small: 'Pequeno',
  medium: 'Médio',
  wide: 'Largo',
  full: 'Faixa',
  tall: 'Alto',
  large: 'Grande',
  big: 'Enorme',
  banner: 'Banner',
  column: 'Coluna',
  portrait: 'Retrato',
  hero: 'Destaque',
  screen: 'Tela cheia',
}

// Rótulos curtos por tipo — inspetor, skins e aria-labels. Fonte única para
// evitar mapas duplicados (antes existiam em SkinsGallery e SkinDetailDialog).
export const WIDGET_TYPE_LABELS: Record<WidgetType, string> = {
  button: 'Botão',
  button_grid: 'Deck',
  stat: 'Indicador',
  timer: 'Timer',
  text: 'Texto',
  slider: 'Controle',
  media_player: 'Mídia',
  html: 'Personalizado',
  system_monitor: 'Monitor',
  pomodoro: 'Pomodoro',
  reminder: 'Lembrete',
  weather: 'Clima',
  clock: 'Relógio',
  stopwatch: 'Cronômetro',
  battery: 'Bateria',
  action_panel: 'Plugin',
}

export const WIDGET_CATALOG_ITEMS: WidgetCatalogItem[] = [
  {
    key: 'media',
    name: 'Controle de Mídia',
    description: 'Player com capa, controles e volume. Sincroniza com o que toca no PC.',
    keywords: ['música', 'musica', 'som', 'áudio', 'audio', 'tocar', 'pausar', 'spotify', 'volume', 'player'],
    quickAction: { namespace: 'media', action: 'create', args: {} },
    sizes: ['small', 'medium', 'large', 'banner', 'portrait', 'hero'],
    singleton: true,
    group: 'controls',
    match: widget => widget.type === 'media_player',
    preview: {
      id: 'gallery-media', type: 'media_player', label: 'Mídia',
      title: 'Midnight City', artist: 'M83', album: 'Hurry Up, We\'re Dreaming',
      playing: true, position_s: 94, duration_s: 243, volume: 40,
      actions: {
        play_pause: { command: 'media.play_pause' },
        next: { command: 'media.next' },
        previous: { command: 'media.previous' },
        set_volume: { command: 'media.set_volume' },
        seek: { command: 'media.seek' },
      },
    },
  },
  {
    key: 'timer',
    name: 'Timer',
    description: 'Contagem regressiva com anel de progresso. Toque no card para iniciar ou pausar.',
    keywords: ['tempo', 'contagem', 'regressiva', 'cozinha', 'alarme', 'cronometrar'],
    quickAction: { namespace: 'timer', action: 'create', args: { duration: 1500, label: 'Timer 25 min' } },
    sizes: ['small', 'medium', 'large', 'wide', 'big', 'hero'],
    singleton: true,
    group: 'essentials',
    match: widget => widget.type === 'timer',
    preview: {
      id: 'gallery-timer', type: 'timer', label: 'Timer 25 min',
      mode: 'countdown', duration: 1500, remaining: 1130, running: true,
    },
  },
  {
    key: 'pomodoro',
    name: 'Pomodoro',
    description: 'Ciclos de foco e pausa com fases e sessões. A técnica completa, não só um timer.',
    keywords: ['foco', 'concentração', 'concentracao', 'estudo', 'trabalho', 'produtividade', 'pausa', 'sessão', 'sessao', 'técnica', 'tecnica'],
    quickAction: { namespace: 'pomodoro', action: 'create', args: {} },
    sizes: ['small', 'medium', 'large', 'big', 'banner', 'hero'],
    singleton: true,
    group: 'essentials',
    match: widget => widget.type === 'pomodoro',
    preview: {
      id: 'gallery-pomodoro', type: 'pomodoro', label: 'Pomodoro',
      phase: 'focus', remaining: 1130, running: true,
      sessions_completed: 1, total_sessions: 4,
      work_duration: 1500, short_break_duration: 300, long_break_duration: 900,
      auto_advance: false,
    },
  },
  {
    key: 'system',
    name: 'Monitor do Sistema',
    description: 'CPU, RAM, rede e disco em tempo real, com histórico em gráfico.',
    keywords: ['desempenho', 'performance', 'processador', 'memória', 'memoria', 'computador', 'pc', 'uso', 'gráfico', 'grafico'],
    quickAction: { namespace: 'system_stats', action: 'get', args: {} },
    sizes: ['small', 'medium', 'large', 'wide', 'big', 'hero'],
    singleton: true,
    group: 'essentials',
    match: widget => widget.type === 'system_monitor',
    preview: {
      id: 'gallery-sysmon', type: 'system_monitor', label: 'Sistema',
      cpu_percent: 34.2, ram_used_mb: 11468, ram_total_mb: 16384,
      net_sent_mb: 2.1, net_recv_mb: 8.4, disk_used_gb: 412, disk_total_gb: 931,
    },
  },
  {
    key: 'weather',
    name: 'Clima',
    description: 'Hero card com condição real, dia/noite e previsão de 3 dias (São Paulo por padrão).',
    keywords: ['temperatura', 'previsão', 'previsao', 'tempo', 'chuva', 'sol', 'graus', 'cidade', 'meteorologia'],
    quickAction: { namespace: 'weather', action: 'get', args: { city: 'São Paulo' } },
    sizes: ['small', 'medium', 'large', 'banner', 'hero'],
    singleton: false,
    group: 'data',
    match: widget => widget.type === 'weather',
    preview: {
      id: 'gallery-weather', type: 'weather', label: 'São Paulo',
      city: 'São Paulo', value: '24', unit: '°C', condition: 'clear', is_day: true,
      temp_trend: 'up', interval: 600,
      forecast: [{ label: 'SEX', temp: 24 }, { label: 'SAB', temp: 24 }, { label: 'DOM', temp: 26 }],
    },
  },
  {
    key: 'clock',
    name: 'Relógio',
    description: 'Hora e data nativas, com segundos e fuso opcional. Atualiza sozinho no dispositivo.',
    keywords: ['hora', 'horário', 'horario', 'data', 'dia', 'segundos', 'despertador'],
    quickAction: { namespace: 'clock', action: 'create', args: { use_24h: true, show_date: true } },
    sizes: ['small', 'medium', 'large', 'wide', 'screen'],
    singleton: true,
    group: 'essentials',
    match: widget => widget.type === 'clock',
    preview: {
      id: 'gallery-clock', type: 'clock', label: 'Relógio',
      timezone: null, use_24h: true, show_seconds: false, show_date: true,
    },
  },
  {
    key: 'stopwatch',
    name: 'Cronômetro',
    description: 'Conta o tempo para cima com voltas, pausa e zerar. Toque no card para iniciar.',
    keywords: ['tempo', 'voltas', 'corrida', 'esporte', 'pausar', 'zerar', 'iniciar'],
    quickAction: { namespace: 'stopwatch', action: 'create', args: { label: 'Cronômetro' } },
    sizes: ['small', 'medium', 'large', 'hero'],
    singleton: true,
    group: 'essentials',
    match: widget => widget.type === 'stopwatch',
    preview: {
      id: 'gallery-stopwatch', type: 'stopwatch', label: 'Cronômetro',
      running: true, elapsed_cs: 8342,
      laps: [{ index: 1, total_cs: 5000 }, { index: 2, total_cs: 8342 }],
    },
  },
  {
    key: 'battery',
    name: 'Bateria',
    description: 'Nível da bateria do host, carregamento e tempo restante (host sem bateria mostra estado vazio).',
    keywords: ['carga', 'energia', 'porcentagem', 'carregando', 'carregador', 'notebook', 'celular'],
    quickAction: { namespace: 'battery', action: 'get', args: {} },
    sizes: ['small', 'medium', 'large', 'wide'],
    singleton: true,
    group: 'data',
    match: widget => widget.type === 'battery',
    preview: {
      id: 'gallery-battery', type: 'battery', label: 'Bateria',
      present: true, percent: 72, plugged: false, time_left_min: 214,
    },
  },
  {
    key: 'bitcoin',
    name: 'Preço do Bitcoin',
    description: 'Indicador HTTP com atualização periódica e sparkline (CoinGecko).',
    keywords: ['dinheiro', 'moeda', 'cripto', 'criptomoeda', 'investimento', 'cotação', 'cotacao', 'valor', 'btc'],
    quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd', json_path: 'bitcoin.usd', label: 'Bitcoin', unit: 'USD', interval: 60 } },
    sizes: ['small', 'medium', 'large', 'wide', 'big', 'banner'],
    singleton: false,
    group: 'data',
    match: widget => widget.type === 'stat' && widget.label === 'Bitcoin',
    preview: {
      id: 'gallery-btc', type: 'stat', label: 'Bitcoin',
      value: '97432', unit: 'USD', interval: 60, last_updated: 'agora',
    },
  },
  {
    key: 'dolar',
    name: 'Cotação do Dólar',
    description: 'Indicador HTTP do câmbio USD→BRL (AwesomeAPI).',
    keywords: ['dinheiro', 'moeda', 'câmbio', 'cambio', 'cotação', 'cotacao', 'real', 'dolar', 'valor', 'viagem', 'eua'],
    quickAction: { namespace: 'http_monitor', action: 'create', args: { url: 'https://economia.awesomeapi.com.br/json/last/USD-BRL', json_path: 'USDBRL.bid', label: 'Dólar', unit: 'BRL', interval: 60 } },
    sizes: ['small', 'medium', 'large', 'wide', 'big', 'banner'],
    singleton: false,
    group: 'data',
    match: widget => widget.type === 'stat' && widget.label === 'Dólar',
    preview: {
      id: 'gallery-usd', type: 'stat', label: 'Dólar',
      value: '5.43', unit: 'BRL', interval: 60, last_updated: 'agora',
    },
  },
  {
    key: 'reminder',
    name: 'Lembrete Diário',
    description: 'Lembrete recorrente nativo. Destaca na hora, persiste e reseta à meia-noite.',
    keywords: ['aviso', 'alerta', 'beber água', 'beber agua', 'rotina', 'compromisso', 'recado', 'anotação', 'anotacao', 'alarme'],
    quickAction: { namespace: 'reminder', action: 'create', args: { title: 'Beber água', time: '15:00' } },
    sizes: ['small', 'medium', 'large', 'tall', 'column', 'portrait'],
    singleton: false,
    group: 'controls',
    match: widget => widget.type === 'reminder',
    preview: {
      id: 'gallery-reminder', type: 'reminder', label: 'Beber água',
      title: 'Beber água', time: '15:00', done: false, due: false,
    },
  },
  {
    key: 'deck',
    name: 'Deck de Botões',
    description: 'Grade estilo Stream Deck com comandos reais. O exemplo combina mídia e perfis. Todos os decks do dispositivo aparecem aqui.',
    keywords: ['atalhos', 'botões', 'botoes', 'comandos', 'streamdeck', 'stream deck', 'programas', 'apps', 'mídia', 'midia', 'perfis'],
    quickAction: { namespace: 'controls', action: 'deck_create', args: { label: 'Modo Foco', columns: 3, buttons: [
      { label: 'Pausar mídia', command: 'media.play_pause', icon: '⏸️' },
      { label: 'Perfil Foco', command: 'system.set_profile', args: { profile: 'ana-pro' }, icon: '🎯' },
      { label: 'Restaurar Perfil', command: 'system.set_profile', args: { profile: 'default' }, icon: '🔄' },
    ] } },
    sizes: WIDGET_SIZE_OPTIONS,
    singleton: false,
    group: 'controls',
    match: widget => widget.type === 'button_grid',
    preview: {
      id: 'gallery-deck', type: 'button_grid', label: 'Modo Foco', columns: 3,
      buttons: [
        { label: 'Pausar mídia', icon: '⏸️', action: { command: 'media.play_pause' } },
        { label: 'Perfil Foco', icon: '🎯', action: { command: 'system.set_profile' } },
        { label: 'Restaurar', icon: '🔄', action: { command: 'system.set_profile' } },
      ],
    },
  },
]

export function catalogItemForWidget(widget: Widget): WidgetCatalogItem | undefined {
  return WIDGET_CATALOG_ITEMS.find(item => item.match(widget))
}

// Normaliza para busca de leigo: minúsculas, sem acentos e sem espaços extras.
// "cronômetro" === "cronometro", "  MÚSICA " === "musica".
export function normalizeSearchText(value: string): string {
  return value
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

// Casa item contra a busca: cada termo digitado precisa aparecer em algum lugar
// (nome, descrição, keywords ou grupo). Multi-termo refina ("tempo foco").
export function matchesCatalogQuery(
  item: WidgetCatalogItem,
  groupLabel: string,
  query: string,
): boolean {
  const normalizedQuery = normalizeSearchText(query)
  if (!normalizedQuery) return true
  const haystack = normalizeSearchText(
    [item.name, item.description, groupLabel, ...item.keywords].join(' '),
  )
  return normalizedQuery.split(' ').every(term => term === '' || haystack.includes(term))
}

export function supportedSizesForWidget(widget: Widget): WidgetSize[] {
  const item = catalogItemForWidget(widget)
  if (item) return item.sizes
  return WIDGET_SIZE_OPTIONS
}

export function formatWidgetSize(size: WidgetSize): string {
  const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
  return `${WIDGET_SIZE_LABELS[size]} ${cols}×${rows}`
}
