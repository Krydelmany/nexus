import { NEXUS_POLAR_DEEP, NEXUS_POLAR_MAIN } from './branding.js'
export { NEXUS_LOGO_CORE, NEXUS_LOGO_POLAR, NEXUS_LOGO_POLAR_LIGHT, NEXUS_LOGO_RIBBONS, NEXUS_LOGO_VIEWBOX, NEXUS_LOGO_WORDMARK, NEXUS_LOGO_WORDMARK_VIEWBOX, NEXUS_POLAR_DEEP, NEXUS_POLAR_MAIN } from './branding.js'

// ==========================================
// 1. Core Config & Payloads
// ==========================================

export interface ConfigUpdatePayload {
    version: string
    layout: DeviceLayout
    // Propostas do chat carregam a base estável; o backend rejeita apply obsoleto
    // se outro cliente mudou estrutura ou configuração nesse intervalo.
    expected_layout_signature?: string
    // Metadados opcionais do Core para medir latência ponta a ponta até o paint.
    trace_id?: string
    t_server_emit_ms?: number
}

export interface LayoutRenderAckPayload {
    trace_id: string
    t_server_emit_ms: number
}

// O backend avisa o device quando algo está sendo processado (o assistente pensando,
// uma skin sendo aplicada), para a tela reagir sem esperar o resultado. Não carrega
// conteúdo: só o tipo da operação e, quando há, o widget alvo.
export type DeviceActivityKind = 'chat' | 'skin' | 'layout'

export interface DeviceActivityPayload {
    id: string
    phase: 'start' | 'end' | 'error'
    kind: DeviceActivityKind
    target_widget_id: string | null
}

// Aparência do device escolhida no desktop. "follow" acompanha o modo do desktop;
// `mode` já vem resolvido pelo Core (é o que o device aplica).
export type DeviceAppearance = 'follow' | 'light' | 'dark'
// Estilo do fundo da tela (vale nos dois modos): liso, luz suave da marca ou pontos.
export type DeviceBackground = 'plain' | 'aurora' | 'dots'

export interface DeviceSettingsPayload {
    appearance: DeviceAppearance
    desktop_mode: 'light' | 'dark'
    aura: boolean
    background: DeviceBackground
    // Escurece a tela das 22h às 6h.
    night_dim: boolean
    mode: 'light' | 'dark'
}

export interface ActionPayload {
    command: string
    args?: Record<string, any>
}

// ==========================================
// 2. Widget Definitions
// ==========================================

export type WidgetType = 'button' | 'button_grid' | 'slider' | 'text' | 'timer' | 'stat' | 'media_player' | 'html' | 'system_monitor' | 'pomodoro' | 'reminder' | 'weather' | 'clock' | 'stopwatch' | 'battery' | 'action_panel'

export type WidgetSize = 'small' | 'medium' | 'wide' | 'full' | 'tall' | 'large' | 'big' | 'banner' | 'column' | 'portrait' | 'hero' | 'screen'

export interface BaseWidget {
    type: WidgetType
    id: string
    label?: string
    // Posição explícita no grid (base 0)
    gridColumn?: number   // 0, 1, 2, 3 dependendo de columns
    gridRow?: number      // 0, 1, 2, ...
    // Tamanho do widget no grid
    size?: WidgetSize     // small=1x1, medium=2x1, large=2x2
    // Campo interno: namespace do plugin responsável (usado pelo tick_loop)
    _source_plugin?: string
    // CSS custom property overrides escopadas ao wrapper deste widget
    // Ex: { "--accent": "#a855f7" } → muda cor de destaque só neste widget
    _style?: Record<string, string>
}

export interface ButtonWidget extends BaseWidget {
    type: 'button'
    icon?: string
    action: ActionPayload
}

// Um botão dentro de um deck (button_grid). action.command DEVE existir no
// command registry do backend — botões com comando inexistente são rejeitados
// na criação (plugin controls) ou sinalizados como "não conectado".
export interface ButtonItem {
    label: string
    icon?: string
    sublabel?: string
    action: ActionPayload
    accent?: string   // cor de acento opcional (chip do ícone) para diferenciar categorias
    // Ícone REAL do app (data URL PNG/SVG), extraído do sistema pelo AppDeckModal.
    // Quando presente, o device renderiza a imagem no lugar do emoji — e o accent
    // acima costuma vir da cor dominante do próprio ícone (deck "veste" o programa).
    icon_b64?: string
}

// Deck estilo Stream Deck: grade de botões NATIVOS funcionais (substitui os
// "decks" fake que a IA pintava em HTML). Cada botão dispara um comando real.
export interface ButtonGridWidget extends BaseWidget {
    type: 'button_grid'
    buttons: ButtonItem[]
    columns?: 2 | 3 | 4   // colunas internas do deck; se ausente, deriva da contagem
    // HTML de tema visual alternativo (igual media_player/system_monitor._skin_html).
    // Recebe os botões via postMessage { type: 'nexus_buttons', data: { buttons: [...] } }
    // e dispara toques com postMessage({ command, args }) — sem dados "ao vivo" (a
    // estrutura só muda quando o deck é editado, não a cada tick).
    _skin_html?: string
}

export interface SliderWidget extends BaseWidget {
    type: 'slider'
    min: number
    max: number
    value: number
    action: ActionPayload
}

export interface TextWidget extends BaseWidget {
    type: 'text'
    content: string
}

export interface TimerWidget extends BaseWidget {
    type: 'timer'
    mode: 'countdown' | 'alarm'
    duration: number
    remaining: number
    running: boolean
}

export interface StatWidget extends BaseWidget {
    type: 'stat'
    value: string
    unit?: string
    last_updated?: string | null
    interval: number
}

// Título-sentinela do estado ocioso do media_player (espelha _IDLE_TITLE em
// services/nexus-core/plugins/media_control/plugin.py). Sem faixa ativa não
// existe capa: o layout pode guardar a última, e o card não deve exibi-la.
export const MEDIA_IDLE_TITLE = 'Nenhuma mídia ativa'

export interface MediaPlayerWidget extends BaseWidget {
    type: 'media_player'
    title: string
    artist: string
    album: string
    playing: boolean
    position_s: number
    duration_s: number
    volume: number
    thumbnail_b64?: string | null
    actions: {
        play_pause: ActionPayload
        next: ActionPayload
        previous: ActionPayload
        set_volume: ActionPayload
        seek: ActionPayload
    }
    _skin_html?: string  // HTML de tema visual alternativo — recebe dados reais via postMessage
}

export interface ConfigField {
    key: string
    label: string
    type: 'text' | 'number' | 'range' | 'toggle'
    default?: string | number | boolean
    min?: number
    max?: number
    step?: number
}

export type JsonPrimitive = string | number | boolean | null
export type JsonValue = JsonPrimitive | JsonValue[] | { [key: string]: JsonValue }
export type HtmlWidgetState = { [key: string]: JsonValue }

export interface HtmlWidgetStateSavePayload {
    widget_id: string
    state: HtmlWidgetState
}

export interface HtmlWidget extends BaseWidget {
    type: 'html'
    html: string          // HTML completo gerado pelo LLM (inclui <style> e <script>)
    _config_schema?: ConfigField[]                       // schema declarado pelo LLM
    _config?: Record<string, string | number | boolean>  // valores atuais (persistidos em layout.json)
    // Estado de interação produzido dentro do iframe (checklist, traços, cartões etc.).
    // Configuração editável continua separada em _config.
    _state?: HtmlWidgetState
    _dynamic_html?: string
    _dynamic_description?: string
    // Documentos adaptados por tamanho. O ativo pode continuar sendo de outro size
    // após um redimensionamento geométrico deliberado, por isso a chave é explícita.
    _html_variants?: Partial<Record<WidgetSize, string>>
    _html_variant_active?: WidgetSize
}

export type PomodoroPhase = 'focus' | 'short_break' | 'long_break'

export interface PomodoroWidget extends BaseWidget {
    type: 'pomodoro'
    phase: PomodoroPhase
    remaining: number            // segundos restantes na fase atual
    running: boolean
    sessions_completed: number   // sessões de foco concluídas neste ciclo
    total_sessions: number       // sessões de foco antes da pausa longa (padrão: 4)
    work_duration: number        // duração do foco em segundos (padrão: 1500)
    short_break_duration: number // pausa curta em segundos (padrão: 300)
    long_break_duration: number  // pausa longa em segundos (padrão: 900)
    auto_advance: boolean        // avança fase automaticamente ao terminar (padrão: false)
}

export type SystemMonitorField = 'cpu' | 'ram' | 'net' | 'disk' | 'sparkline'

export interface SystemMonitorWidget extends BaseWidget {
    type: 'system_monitor'
    cpu_percent: number
    ram_used_mb: number
    ram_total_mb: number
    // Campos opcionais — presentes quando detailed=true
    net_sent_mb?: number
    net_recv_mb?: number
    disk_used_gb?: number
    disk_total_gb?: number
    // Controla quais seções são exibidas. Ausente/vazio = mostra tudo.
    // Ex: ["ram"] mostra só o gauge de RAM; ["cpu", "sparkline"] CPU + histórico.
    display_fields?: SystemMonitorField[]
    // HTML de tema visual alternativo (igual ao media_player._skin_html).
    // Recebe dados via postMessage { type: 'nexus_sysmon', data: {...} }.
    // String vazia = remove skin e volta ao tema nativo.
    _skin_html?: string
}

// Lembrete recorrente diário NATIVO (remédio, água, tarefa). Estado vive no backend
// (persiste, dispara via on_tick, reseta a cada dia) — diferente do HTML inerte.
export interface ReminderWidget extends BaseWidget {
    type: 'reminder'
    title: string          // o que lembrar (ex: 'Remédio')
    time: string           // horário HH:MM (24h)
    done: boolean          // marcado como feito hoje
    due: boolean           // chegou a hora e ainda não foi feito (computado no on_tick)
    _last_reset?: string   // YYYY-MM-DD do último reset diário
}

export type WeatherCondition = 'clear' | 'clouds' | 'fog' | 'rain' | 'snow' | 'storm'
export type WeatherTrend = 'up' | 'down' | 'same'

export interface WeatherForecastDay {
    label: string   // dia da semana abreviado em PT-BR (SEG/TER/QUA/...)
    temp: number    // temperatura máxima do dia
}

// Clima com tipo próprio (não mais 'stat' genérico) — a condição real (WMO
// weathercode mapeado no backend) dirige cor/ícone/animação no device.
export interface WeatherWidget extends BaseWidget {
    type: 'weather'
    city: string
    value: string                    // temperatura atual (string, mesmo padrão do stat)
    unit: string                     // '°C'
    condition: WeatherCondition
    is_day: boolean                  // dia/noite real do local (current_weather.is_day)
    temp_trend: WeatherTrend         // comparado ao máximo de ontem
    forecast?: WeatherForecastDay[]  // próximos 3 dias
    last_updated?: string | null
    interval: number
}

// Relógio com data — o device calcula o horário localmente; o backend só guarda
// a configuração (timezone/24h/segundos/data). Sem tick de servidor.
export interface ClockWidget extends BaseWidget {
    type: 'clock'
    timezone?: string | null   // IANA; null/ausente = timezone local do device
    use_24h: boolean
    show_seconds: boolean
    show_date: boolean
}

// Volta do cronômetro — index é 1-based; total_cs é o acumulado no momento da volta.
export interface StopwatchLap {
    index: number
    total_cs: number
}

// Cronômetro crescente. O device interpola centésimos localmente enquanto
// running=true; o backend corrige a deriva a cada tick (elapsed_cs += 100).
export interface StopwatchWidget extends BaseWidget {
    type: 'stopwatch'
    running: boolean
    elapsed_cs: number
    laps?: StopwatchLap[]
}

// Bateria do host. present=false = máquina sem bateria física (desktop/Pi na tomada).
export interface BatteryWidget extends BaseWidget {
    type: 'battery'
    present: boolean
    percent: number
    plugged: boolean
    time_left_min?: number | null
}

// Painel de um plugin de botão (action package). O estado ao vivo não fica no
// layout: chega pelo evento 'action_package_state' (ver ActionPackageSnapshot).
export interface ActionPanelWidget extends BaseWidget {
    type: 'action_panel'
    plugin_id: string
}

// Union Type for all valid Widgets
export type Widget = ButtonWidget | ButtonGridWidget | SliderWidget | TextWidget | TimerWidget | StatWidget | MediaPlayerWidget | HtmlWidget | SystemMonitorWidget | PomodoroWidget | ReminderWidget | WeatherWidget | ClockWidget | StopwatchWidget | BatteryWidget | ActionPanelWidget

// ==========================================
// 3. Layout Structure
// ==========================================

// Dimensões de cada tamanho de widget (colunas × rows)
export const WIDGET_SIZE_DIMENSIONS: Record<WidgetSize, { cols: number; rows: number }> = {
    small:    { cols: 1, rows: 1 },
    medium:   { cols: 2, rows: 1 },
    wide:     { cols: 3, rows: 1 },
    full:     { cols: 4, rows: 1 },
    tall:     { cols: 1, rows: 2 },
    large:    { cols: 2, rows: 2 },
    big:      { cols: 3, rows: 2 },
    banner:   { cols: 4, rows: 2 },
    column:   { cols: 1, rows: 3 },
    portrait: { cols: 2, rows: 3 },
    hero:     { cols: 4, rows: 3 },
    screen:   { cols: 4, rows: 4 },  // ocupa todas as colunas e linhas — modo foco de tela cheia
}

// ==========================================
// Geometria canônica do device — Raspberry Pi 7" (800×480)
// ==========================================
// Fonte ÚNICA de px do frontend (device + previews do desktop). O backend
// espelha estes valores em services/nexus-core/prompts/system_prompt.py
// (build_dimensions_context) — mudou aqui, mudou lá.
export const GRID_GEOMETRY = {
    STAGE_WIDTH: 800,
    STAGE_HEIGHT: 480,
    STATUS_BAR_HEIGHT: 30,
    PADDING: 10,        // padding do grid em cada lado
    GAP: 10,            // gap entre células (colunas e linhas)
    TOTAL_WIDTH: 780,   // STAGE_WIDTH − 2×PADDING
    GRID_HEIGHT: 430,   // STAGE_HEIGHT − STATUS_BAR_HEIGHT − 2×PADDING
    ROWS: 4,            // linhas fixas — a grade preenche a tela e nunca rola
    ROW_HEIGHT: 100,    // (GRID_HEIGHT − 3×GAP) / ROWS
} as const

// Altura real em px de cada size (N linhas somam os gaps intermediários)
export const SIZE_HEIGHT: Record<WidgetSize, number> = {
    small:    GRID_GEOMETRY.ROW_HEIGHT,                                     // 100
    medium:   GRID_GEOMETRY.ROW_HEIGHT,                                     // 100
    wide:     GRID_GEOMETRY.ROW_HEIGHT,                                     // 100
    full:     GRID_GEOMETRY.ROW_HEIGHT,                                     // 100
    tall:     GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP,             // 210
    large:    GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP,             // 210
    big:      GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP,             // 210
    banner:   GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP,             // 210
    column:   GRID_GEOMETRY.ROW_HEIGHT * 3 + GRID_GEOMETRY.GAP * 2,         // 320
    portrait: GRID_GEOMETRY.ROW_HEIGHT * 3 + GRID_GEOMETRY.GAP * 2,         // 320
    hero:     GRID_GEOMETRY.ROW_HEIGHT * 3 + GRID_GEOMETRY.GAP * 2,         // 320
    screen:   GRID_GEOMETRY.GRID_HEIGHT,                                    // 430 — tela cheia
}

// Span de colunas de cada size (atalho para WIDGET_SIZE_DIMENSIONS[size].cols)
export const SIZE_COL_SPAN: Record<WidgetSize, number> = {
    small:    WIDGET_SIZE_DIMENSIONS.small.cols,
    medium:   WIDGET_SIZE_DIMENSIONS.medium.cols,
    wide:     WIDGET_SIZE_DIMENSIONS.wide.cols,
    full:     WIDGET_SIZE_DIMENSIONS.full.cols,
    tall:     WIDGET_SIZE_DIMENSIONS.tall.cols,
    large:    WIDGET_SIZE_DIMENSIONS.large.cols,
    big:      WIDGET_SIZE_DIMENSIONS.big.cols,
    banner:   WIDGET_SIZE_DIMENSIONS.banner.cols,
    column:   WIDGET_SIZE_DIMENSIONS.column.cols,
    portrait: WIDGET_SIZE_DIMENSIONS.portrait.cols,
    hero:     WIDGET_SIZE_DIMENSIONS.hero.cols,
    screen:   WIDGET_SIZE_DIMENSIONS.screen.cols,
}

// Largura real em px de um widget dado o span e o nº de colunas do grid
export function calcWidgetWidth(colSpan: number, layoutColumns: number): number {
    const { TOTAL_WIDTH, GAP } = GRID_GEOMETRY
    const colWidth = (TOTAL_WIDTH - (layoutColumns - 1) * GAP) / layoutColumns
    return Math.round(colSpan * colWidth + (colSpan - 1) * GAP)
}

// Tamanho padrão por tipo de widget
export const DEFAULT_WIDGET_SIZE: Record<WidgetType, WidgetSize> = {
    button: 'small',
    button_grid: 'large',
    stat: 'small',
    timer: 'large',
    text: 'small',
    slider: 'medium',
    media_player: 'large',
    html: 'medium',
    system_monitor: 'large',
    pomodoro: 'large',
    reminder: 'large',
    weather: 'large',
    clock: 'medium',
    stopwatch: 'large',
    battery: 'small',
    action_panel: 'large',
}

// ==========================================
// Rótulos genéricos — quando o card não precisa se apresentar
// ==========================================
// O nome do TIPO ("Relógio", "Bateria", "Media Player") repetido no topo do card
// não informa nada — o visual já diz o que ele é. Rótulo CUSTOM (ex: "Remédio da
// Maria", "Beber água") continua sendo mostrado: é intenção do usuário.
export const GENERIC_WIDGET_LABELS: Record<WidgetType, string[]> = {
    button: ['botão', 'botao', 'button'],
    button_grid: ['deck', 'deck de botões', 'deck de botoes', 'atalhos', 'programas'],
    slider: ['ajuste', 'slider', 'controle'],
    text: ['texto', 'text', 'notas'],
    timer: ['timer', 'temporizador'],
    stat: ['leitura', 'indicador', 'stat'],
    media_player: ['media player', 'mídia', 'midia', 'controle de mídia', 'controle de midia'],
    html: ['widget dinâmico', 'widget dinamico', 'widget html', 'html'],
    system_monitor: ['sistema', 'monitor do sistema', 'system monitor'],
    pomodoro: ['pomodoro'],
    reminder: ['lembrete', 'lembrete diário', 'lembrete diario'],
    weather: ['clima', 'tempo'],
    clock: ['relógio', 'relogio', 'clock', 'horário', 'horario'],
    stopwatch: ['cronômetro', 'cronometro', 'stopwatch'],
    battery: ['bateria', 'battery'],
    action_panel: ['plugin', 'painel do plugin'],
}

/**
 * Título visível do widget: devolve '' quando o rótulo é o genérico do tipo
 * (o card fica sem nameplate e cede o espaço ao conteúdo).
 */
export function widgetTitle(type: WidgetType, label?: string | null): string {
    const value = (label ?? '').trim()
    if (!value) return ''
    const generics = GENERIC_WIDGET_LABELS[type] ?? []
    return generics.includes(value.toLowerCase()) ? '' : value
}

// Escala adaptativa compartilhada pelo device e por seus previews no desktop.
// O perfil pode pedir 1.3×, mas a altura física dos cards continua 100/210px:
// detalhes usam um teto por número de linhas e o dado principal recebe orçamento
// próprio. HTML fica fora do teto porque possui auto-fit dentro do iframe.
export interface WidgetLayoutMetrics {
    size: WidgetSize
    rows: number
    effectiveCols: number
    width: number
    height: number
    requestedScale: number
    contentScale: number
    primaryScale: number
    isScaled: boolean
    compactForScale: boolean
}

const CONTENT_SCALE_CAP_BY_ROWS: Record<number, number> = {
    1: 1.08,
    2: 1.15,
    3: 1.22,
    4: 1.3,
}

const PRIMARY_SCALE_CAP_BY_ROWS: Record<number, number> = {
    1: 1.15,
    2: 1.25,
    3: 1.3,
    4: 1.3,
}

function parseUiScale(value: string | undefined): number {
    const parsed = Number.parseFloat(value ?? '1')
    return Number.isFinite(parsed) && parsed >= 1 ? parsed : 1
}

export function getEffectiveWidgetCols(widget: Widget, layoutColumns: number): number {
    const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type]
    const { cols } = WIDGET_SIZE_DIMENSIONS[size]
    const startCol = widget.gridColumn ?? 0
    const maxSpan = layoutColumns - startCol
    return Math.min(cols, maxSpan > 0 ? maxSpan : layoutColumns)
}

export function getWidgetLayoutMetrics(
    widget: Widget,
    layoutColumns: number,
    uiScaleOrTheme: number | Record<string, string> = 1,
): WidgetLayoutMetrics {
    const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type]
    const { rows } = WIDGET_SIZE_DIMENSIONS[size]
    const effectiveCols = getEffectiveWidgetCols(widget, layoutColumns)
    const requestedScale = typeof uiScaleOrTheme === 'number'
        ? Math.max(1, uiScaleOrTheme)
        : parseUiScale(uiScaleOrTheme['--ui-scale'])
    const rowKey = Math.max(1, Math.min(rows, 4))

    const contentScale = widget.type === 'html'
        ? requestedScale
        : Math.min(requestedScale, CONTENT_SCALE_CAP_BY_ROWS[rowKey])
    const primaryScale = widget.type === 'html'
        ? requestedScale
        : Math.min(requestedScale, PRIMARY_SCALE_CAP_BY_ROWS[rowKey])

    return {
        size,
        rows,
        effectiveCols,
        width: calcWidgetWidth(effectiveCols, layoutColumns),
        height: SIZE_HEIGHT[size],
        requestedScale,
        contentScale,
        primaryScale,
        isScaled: requestedScale > 1.01,
        compactForScale: requestedScale > 1.01 && rows <= 2,
    }
}

export interface DeviceLayout {
    widgets: Widget[]
    columns: 2 | 3 | 4
    rows?: number  // Limite de rows (ex: 4 para Raspberry Pi 800x480)
    // Overrides de CSS custom properties para acessibilidade/theming (Ideia 4 TCC)
    // Ex: { "--font-size-base": "18px", "--surface-1": "#0a0a0a" }
    theme?: Record<string, string>
}

export type { PluginVersionState, PluginDeploymentState, PluginAssessment, PluginReviewCapability, PluginReviewProvider, PluginReviewPolicy, PluginReviewEvidence, PluginReview, PluginVersion, PluginDeployment, CatalogPackage, PluginCatalog, PluginCatalogError, ActionPackageParam, ActionPackageAction, ActionPackageCircuit, ActionPackageTraceStep, ActionPackageSnapshot, ActionPackageOrigin, ActionContract, ActionStateField, ActionSpecDocument, ActionScenarioStep, ActionScenario, ActionProposalStatus, ActionProposalSummary, ActionProposal, ActionProposalDetail, ActionCandidateStatus, ActionCandidateScenario, ActionCandidateSummary, ActionCandidateAttempt, ActionCandidateDetail } from './plugins'

// ==========================================
// 4. Design tokens do device — fonte única
// ==========================================
// O device aplica este record no :root via JS (main.tsx) antes do render; o
// desktop reutiliza o MESMO record nos previews (style inline) e na injeção em
// iframes (texto CSS). Antes existiam 3 cópias divergentes (index.css do device,
// FS_CSS_VARS do App.tsx e deviceTokens.ts do desktop) — não duplique de novo.
//
// --accent-subtle/--accent-glow usam color-mix(var(--accent)) em vez de rgba
// fixo para continuarem acompanhando o acento quando um perfil o sobrescreve.
export const DEVICE_THEME_TOKENS: Record<string, string> = {
    // Fundo profundo: os cards usam --surface-1 (#1a1a1d); um --bg mais claro que
    // isso faria os widgets sumirem no fundo (dependiam só da sombra).
    '--bg': '#0c0c0e',
    '--surface-1': '#1a1a1d',
    '--surface-2': '#232326',
    '--surface-3': '#2d2d31',
    '--border': '#2d2d31',
    '--border-hover': '#3d3d42',

    '--text-primary': '#ececef',
    '--text-secondary': '#a0a0a8',
    '--text-tertiary': '#6b6b73',
    '--text-disabled': '#4a4a52',

    // Acento padrão = azul Polar da marca (o mesmo do desktop e da marca Nexus).
    '--accent': NEXUS_POLAR_MAIN,
    '--accent-subtle': 'color-mix(in srgb, var(--accent) 8%, transparent)',
    '--accent-glow': 'color-mix(in srgb, var(--accent) 15%, transparent)',
    // Texto sobre um fundo no acento (botão primário): escuro no azul claro do modo escuro.
    '--on-accent': '#0c0c0e',

    '--timer-orange': '#F59E0B',
    '--cpu-blue': '#3B82F6',
    '--stat-cyan': '#22D3EE',
    '--spotify-green': '#1DB954',
    '--success': '#22C55E',
    '--error': '#EF4444',

    // Família iOS Blue — identidade compartilhada com o desktop (themes.ts)
    // (o nome "ios-blue" ficou por compatibilidade com skins e widgets; o valor é Polar)
    '--ios-blue': NEXUS_POLAR_MAIN,
    '--ios-blue-light': '#94DEFA',

    '--font-sans': "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    '--font-mono': "'JetBrains Mono', 'Fira Code', monospace",

    // Escala de movimento — uma fonte só para o device e os previews. Antes cada
    // componente repetia 120/350/380ms e curvas soltas, o que fazia a mesma
    // interação ter "peso" diferente em telas diferentes.
    '--motion-instant': '90ms',    // feedback de toque (press)
    '--motion-fast': '160ms',      // hover/chip/troca de estado local
    '--motion-base': '240ms',      // entrada de conteúdo, troca de dados
    '--motion-slow': '400ms',      // transição de tela/painel, saída em stagger
    '--ease-out': 'cubic-bezier(0.22, 1, 0.36, 1)',
    '--ease-emphasis': 'cubic-bezier(0.16, 1, 0.3, 1)',
    '--ease-in-out': 'cubic-bezier(0.65, 0, 0.35, 1)',
}

// Modo claro do device: só o que muda em relação ao escuro. Aplicado no wrapper do
// DeviceScreen (cascateia para os widgets nativos). Skins e HTML gerado com cor fixa
// continuam escuros (ver keepsDarkSurface): foram desenhados para o fundo escuro.
// --accent-subtle/--accent-glow são redeclarados para recalcular com o novo acento.
export const DEVICE_THEME_TOKENS_LIGHT: Record<string, string> = {
    '--bg': '#EEEFF2',
    '--surface-1': '#FFFFFF',
    '--surface-2': '#F5F5F8',
    '--surface-3': '#E7E8EC',
    '--border': '#E2E3E8',
    '--border-hover': '#D2D4DA',

    '--text-primary': '#111113',
    '--text-secondary': '#4B4C55',
    '--text-tertiary': '#6B6C75',
    '--text-disabled': '#A3A4AC',

    '--accent': NEXUS_POLAR_DEEP,
    '--accent-subtle': 'color-mix(in srgb, var(--accent) 10%, transparent)',
    '--accent-glow': 'color-mix(in srgb, var(--accent) 18%, transparent)',
    '--on-accent': '#FFFFFF',
    '--ios-blue': NEXUS_POLAR_DEEP,
    '--ios-blue-light': NEXUS_POLAR_MAIN,

    '--timer-orange': '#D97706',
    '--cpu-blue': '#2563EB',
    '--stat-cyan': '#0E9FB8',
    '--success': '#16A34A',
    '--error': '#DC2626',
}

// Mesmo record como texto CSS, para injetar num :root de iframe isolado (var()
// não atravessa a fronteira do iframe, a injeção precisa ser manual).
export const DEVICE_THEME_CSS = Object.entries(DEVICE_THEME_TOKENS)
    .map(([key, value]) => `${key}: ${value};`)
    .join('\n  ')

// Aplica os tokens como custom properties no elemento alvo (default: <html>).
export function applyDeviceThemeTokens(target: HTMLElement): void {
    for (const [key, value] of Object.entries(DEVICE_THEME_TOKENS)) {
        target.style.setProperty(key, value)
    }
}

// ---------------------------------------------------------------------------
// Skins HTML — documento do iframe. Fonte única para o device (render real) e o
// desktop (palco, painel lateral e prévias), para os dois mostrarem o mesmo.
// ---------------------------------------------------------------------------

// Tokens do design system + alias do system monitor — fonte única em shared-types.
export const SKIN_CSS_VARS = `${DEVICE_THEME_CSS}
  --sysmon-accent: var(--stat-cyan);`

function themeToCss(theme?: Record<string, string>): string {
  if (!theme) return ''
  return Object.entries(theme)
    .filter(([key]) => key.startsWith('--'))
    .map(([key, value]) => `${key}: ${value};`)
    .join('\n      ')
}

// Skins também vivem em iframe. Quando um perfil amplia os tokens usados pelo
// HTML, mede o conteúdo e reduz somente o necessário para impedir clipping.
function autofitScript(w: number, h: number): string {
  return `<script>
(function () {
  var W = ${w}, H = ${h}, b = document.body, B = b.style, raf = 0;
  var ORIG = { h: B.height, ov: B.overflow };
  function fit() {
    raf = 0;
    try {
      B.transform = 'none'; B.height = 'auto'; B.overflow = 'visible';
      var sw = b.scrollWidth, sh = b.scrollHeight;
      var s = Math.min(W / sw, H / sh, 1);
      if (s < 1 && isFinite(s) && s > 0) {
        B.transformOrigin = 'top center'; B.transform = 'scale(' + s + ')';
      } else {
        B.height = ORIG.h; B.overflow = ORIG.ov; B.transform = 'none';
      }
    } catch (e) {}
  }
  function schedule() { if (!raf) raf = requestAnimationFrame(fit); }
  schedule();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(schedule);
  window.addEventListener('load', schedule);
  setTimeout(schedule, 150); setTimeout(schedule, 500);
  try { new MutationObserver(schedule).observe(b, { childList: true, subtree: true, characterData: true }); } catch (e) {}
})();
</script>`
}

/** Quem está usando o painel. A skin lê em `window.nexusUser` (ex.: nome no prompt). */
export interface SkinViewer {
  firstName?: string | null
}

// JSON dentro de <script>: escapa "<" para um nome não fechar a tag.
function viewerScript(viewer?: SkinViewer): string {
  const firstName = viewer?.firstName?.trim()
  if (!firstName) return ''
  const json = JSON.stringify({ firstName }).replace(/</g, '\\u003c')
  return `<script>window.nexusUser = ${json};</script>`
}

export function buildSkinSrcDoc(
  html: string,
  w: number,
  h: number,
  theme?: Record<string, string>,
  viewer?: SkinViewer,
): string {
  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    :root {
      ${SKIN_CSS_VARS}
      ${themeToCss(theme)}
      --widget-width: ${w}px;
      --widget-height: ${h}px;
    }
    *, *::before, *::after { box-sizing: border-box; }
    html, body {
      margin: 0; padding: 0;
      width: ${w}px; height: ${h}px;
      overflow: hidden;
      position: relative;
    }
  </style>
  ${viewerScript(viewer)}
</head>
<body>${html}${autofitScript(w, h)}</body>
</html>`
}

// ---------------------------------------------------------------------------
// Modo claro do device — regra única para o device e as prévias do desktop.
// ---------------------------------------------------------------------------

// Qualquer cor escrita à mão: hex (fora de entidade HTML como &#8226;), funções de
// cor e white/black como valor de propriedade de cor. Um widget com uma delas foi
// desenhado para UM fundo, então trocar os tokens por baixo dele o quebraria.
const LITERAL_COLOR = new RegExp([
  '(?<!&)#[0-9a-f]{3,8}\\b',
  '\\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\\(',
  '(?:color|background|fill|stroke|border|shadow|outline)[\\w-]*\\s*[:=]\\s*["\']?[^;"\'{}<>]*\\b(?:white|black)\\b',
].join('|'), 'i')

/**
 * HTML gerado que acompanha o modo claro/escuro: pinta só com os tokens do design
 * system (var(--surface-*), var(--text-*)...) e nenhuma cor literal. Calculado a
 * partir do HTML ATIVO (não de uma marca salva), então vale para qualquer origem —
 * geração, refino, variante de tamanho — e nunca fica desatualizado. Na dúvida,
 * responde false e o widget continua escuro, como sempre foi.
 */
export function isThemeAdaptiveHtml(html: string | undefined): boolean {
  if (!html?.trim()) return false
  return /var\(--(?:bg|surface|text)/.test(html) && !LITERAL_COLOR.test(html)
}

// Quem continua escuro no modo claro: skins (iframe com cores próprias, desenhadas
// para o escuro) e HTML gerado com cor fixa. Os nativos — mídia e clima inclusive —
// pintam com os tokens e acompanham o modo.
export function keepsDarkSurface(widget: Widget): boolean {
  if ((widget as { _skin_html?: string })._skin_html) return true
  if (widget.type === 'html') return !isThemeAdaptiveHtml(widget.html)
  return false
}
