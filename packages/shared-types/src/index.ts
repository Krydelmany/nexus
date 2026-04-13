// ==========================================
// 1. Core Config & Payloads
// ==========================================

export interface ConfigUpdatePayload {
    version: string
    layout: DeviceLayout
}

export interface ActionPayload {
    command: string
    args?: Record<string, any>
}

// ==========================================
// 2. Widget Definitions
// ==========================================

export type WidgetType = 'button' | 'slider' | 'text' | 'timer' | 'stat' | 'media_player' | 'html'

export type WidgetSize = 'small' | 'medium' | 'tall' | 'large' | 'full' | 'screen'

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
}

export interface ButtonWidget extends BaseWidget {
    type: 'button'
    icon?: string
    action: ActionPayload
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
    mode: 'countdown' | 'pomodoro' | 'alarm'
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

export interface HtmlWidget extends BaseWidget {
    type: 'html'
    html: string          // HTML completo gerado pelo LLM (inclui <style> e <script>)
    _config_schema?: ConfigField[]                       // schema declarado pelo LLM
    _config?: Record<string, string | number | boolean>  // valores atuais (persistidos em layout.json)
    _dynamic_html?: string
    _dynamic_description?: string
}

// Union Type for all valid Widgets
export type Widget = ButtonWidget | SliderWidget | TextWidget | TimerWidget | StatWidget | MediaPlayerWidget | HtmlWidget

// ==========================================
// 3. Layout Structure
// ==========================================

// Dimensões de cada tamanho de widget (colunas × rows)
export const WIDGET_SIZE_DIMENSIONS: Record<WidgetSize, { cols: number; rows: number }> = {
    small:  { cols: 1, rows: 1 },
    medium: { cols: 2, rows: 1 },
    tall:   { cols: 1, rows: 2 },
    large:  { cols: 2, rows: 2 },
    full:   { cols: 4, rows: 1 },
    screen: { cols: 4, rows: 4 },  // ocupa todas as colunas e linhas — modo foco de tela cheia
}

// Tamanho padrão por tipo de widget
export const DEFAULT_WIDGET_SIZE: Record<WidgetType, WidgetSize> = {
    button: 'small',
    stat: 'small',
    timer: 'small',
    text: 'small',
    slider: 'medium',
    media_player: 'medium',
    html: 'medium',
}

export interface DeviceLayout {
    widgets: Widget[]
    columns: 2 | 3 | 4
    rows?: number  // Limite de rows (ex: 4 para Raspberry Pi 800x480)
    // Overrides de CSS custom properties para acessibilidade/theming (Ideia 4 TCC)
    // Ex: { "--font-size-base": "18px", "--surface-1": "#0a0a0a" }
    theme?: Record<string, string>
}
