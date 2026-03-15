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

export type WidgetType = 'button' | 'slider' | 'text' | 'timer' | 'stat' | 'media_player'

export interface BaseWidget {
    type: WidgetType
    id: string
    label?: string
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
}

// Union Type for all valid Widgets
export type Widget = ButtonWidget | SliderWidget | TextWidget | TimerWidget | StatWidget | MediaPlayerWidget

// ==========================================
// 3. Layout Structure
// ==========================================
export interface DeviceLayout {
    widgets: Widget[]
    columns: 2 | 3 | 4
}
