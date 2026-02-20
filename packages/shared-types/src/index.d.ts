export interface ConfigUpdatePayload {
    version: string;
    layout: DeviceLayout;
}
export interface ActionPayload {
    command: string;
    args?: Record<string, any>;
}
export type WidgetType = 'button' | 'slider' | 'text' | 'timer';
export interface BaseWidget {
    type: WidgetType;
    id: string;
    label?: string;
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
export type Widget = ButtonWidget | SliderWidget | TextWidget;
export interface DeviceLayout {
    widgets: Widget[];
    columns: 2 | 3 | 4;
}
//# sourceMappingURL=index.d.ts.map