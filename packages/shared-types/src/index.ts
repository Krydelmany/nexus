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

export type WidgetType = 'button' | 'slider' | 'text' | 'timer'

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

// Union Type for all valid Widgets
export type Widget = ButtonWidget | SliderWidget | TextWidget

// ==========================================
// 3. Layout Structure
// ==========================================
export interface DeviceLayout {
    widgets: Widget[]
    columns: 2 | 3 | 4
}
