export interface ConfigUpdatePayload {
    version: string;
    layout: DeviceLayout;
}
export interface ActionPayload {
    command: string;
    args?: Record<string, any>;
}
export type WidgetType = 'button' | 'slider' | 'text' | 'timer' | 'stat' | 'media_player' | 'html';
export type WidgetSize = 'small' | 'medium' | 'tall' | 'large' | 'full' | 'screen';
export interface BaseWidget {
    type: WidgetType;
    id: string;
    label?: string;
    gridColumn?: number;
    gridRow?: number;
    size?: WidgetSize;
    _source_plugin?: string;
}
export interface ButtonWidget extends BaseWidget {
    type: 'button';
    icon?: string;
    action: ActionPayload;
}
export interface SliderWidget extends BaseWidget {
    type: 'slider';
    min: number;
    max: number;
    value: number;
    action: ActionPayload;
}
export interface TextWidget extends BaseWidget {
    type: 'text';
    content: string;
}
export interface TimerWidget extends BaseWidget {
    type: 'timer';
    mode: 'countdown' | 'pomodoro' | 'alarm';
    duration: number;
    remaining: number;
    running: boolean;
}
export interface StatWidget extends BaseWidget {
    type: 'stat';
    value: string;
    unit?: string;
    last_updated?: string | null;
    interval: number;
}
export interface MediaPlayerWidget extends BaseWidget {
    type: 'media_player';
    title: string;
    artist: string;
    album: string;
    playing: boolean;
    position_s: number;
    duration_s: number;
    volume: number;
    thumbnail_b64?: string | null;
    actions: {
        play_pause: ActionPayload;
        next: ActionPayload;
        previous: ActionPayload;
        set_volume: ActionPayload;
        seek: ActionPayload;
    };
    _skin_html?: string;
}
export interface ConfigField {
    key: string;
    label: string;
    type: 'text' | 'number' | 'range' | 'toggle';
    default?: string | number | boolean;
    min?: number;
    max?: number;
    step?: number;
}
export interface HtmlWidget extends BaseWidget {
    type: 'html';
    html: string;
    _config_schema?: ConfigField[];
    _config?: Record<string, string | number | boolean>;
    _dynamic_html?: string;
    _dynamic_description?: string;
}
export type Widget = ButtonWidget | SliderWidget | TextWidget | TimerWidget | StatWidget | MediaPlayerWidget | HtmlWidget;
export declare const WIDGET_SIZE_DIMENSIONS: Record<WidgetSize, {
    cols: number;
    rows: number;
}>;
export declare const DEFAULT_WIDGET_SIZE: Record<WidgetType, WidgetSize>;
export interface DeviceLayout {
    widgets: Widget[];
    columns: 2 | 3 | 4;
    rows?: number;
    theme?: Record<string, string>;
}
