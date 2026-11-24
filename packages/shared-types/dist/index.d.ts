export { NEXUS_LOGO_CORE, NEXUS_LOGO_POLAR, NEXUS_LOGO_POLAR_LIGHT, NEXUS_LOGO_RIBBONS, NEXUS_LOGO_VIEWBOX, NEXUS_LOGO_WORDMARK, NEXUS_LOGO_WORDMARK_VIEWBOX, NEXUS_POLAR_DEEP, NEXUS_POLAR_MAIN } from './branding.js';
export interface ConfigUpdatePayload {
    version: string;
    layout: DeviceLayout;
    expected_layout_signature?: string;
    trace_id?: string;
    t_server_emit_ms?: number;
}
export interface LayoutRenderAckPayload {
    trace_id: string;
    t_server_emit_ms: number;
}
export type DeviceActivityKind = 'chat' | 'skin' | 'layout';
export interface DeviceActivityPayload {
    id: string;
    phase: 'start' | 'end' | 'error';
    kind: DeviceActivityKind;
    target_widget_id: string | null;
}
export type DeviceAppearance = 'follow' | 'light' | 'dark';
export type DeviceBackground = 'plain' | 'aurora' | 'dots';
export interface DeviceSettingsPayload {
    appearance: DeviceAppearance;
    desktop_mode: 'light' | 'dark';
    aura: boolean;
    background: DeviceBackground;
    night_dim: boolean;
    mode: 'light' | 'dark';
}
export interface ActionPayload {
    command: string;
    args?: Record<string, any>;
}
export type WidgetType = 'button' | 'button_grid' | 'slider' | 'text' | 'timer' | 'stat' | 'media_player' | 'html' | 'system_monitor' | 'pomodoro' | 'reminder' | 'weather' | 'clock' | 'stopwatch' | 'battery' | 'action_panel';
export type WidgetSize = 'small' | 'medium' | 'wide' | 'full' | 'tall' | 'large' | 'big' | 'banner' | 'column' | 'portrait' | 'hero' | 'screen';
export interface BaseWidget {
    type: WidgetType;
    id: string;
    label?: string;
    gridColumn?: number;
    gridRow?: number;
    size?: WidgetSize;
    _source_plugin?: string;
    _style?: Record<string, string>;
}
export interface ButtonWidget extends BaseWidget {
    type: 'button';
    icon?: string;
    action: ActionPayload;
}
export interface ButtonItem {
    label: string;
    icon?: string;
    sublabel?: string;
    action: ActionPayload;
    accent?: string;
    icon_b64?: string;
}
export interface ButtonGridWidget extends BaseWidget {
    type: 'button_grid';
    buttons: ButtonItem[];
    columns?: 2 | 3 | 4;
    _skin_html?: string;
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
    mode: 'countdown' | 'alarm';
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
export declare const MEDIA_IDLE_TITLE = "Nenhuma m\u00EDdia ativa";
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
export type JsonPrimitive = string | number | boolean | null;
export type JsonValue = JsonPrimitive | JsonValue[] | {
    [key: string]: JsonValue;
};
export type HtmlWidgetState = {
    [key: string]: JsonValue;
};
export interface HtmlWidgetStateSavePayload {
    widget_id: string;
    state: HtmlWidgetState;
}
export interface HtmlWidget extends BaseWidget {
    type: 'html';
    html: string;
    _config_schema?: ConfigField[];
    _config?: Record<string, string | number | boolean>;
    _state?: HtmlWidgetState;
    _dynamic_html?: string;
    _dynamic_description?: string;
    _html_variants?: Partial<Record<WidgetSize, string>>;
    _html_variant_active?: WidgetSize;
}
export type PomodoroPhase = 'focus' | 'short_break' | 'long_break';
export interface PomodoroWidget extends BaseWidget {
    type: 'pomodoro';
    phase: PomodoroPhase;
    remaining: number;
    running: boolean;
    sessions_completed: number;
    total_sessions: number;
    work_duration: number;
    short_break_duration: number;
    long_break_duration: number;
    auto_advance: boolean;
}
export type SystemMonitorField = 'cpu' | 'ram' | 'net' | 'disk' | 'sparkline';
export interface SystemMonitorWidget extends BaseWidget {
    type: 'system_monitor';
    cpu_percent: number;
    ram_used_mb: number;
    ram_total_mb: number;
    net_sent_mb?: number;
    net_recv_mb?: number;
    disk_used_gb?: number;
    disk_total_gb?: number;
    display_fields?: SystemMonitorField[];
    _skin_html?: string;
}
export interface ReminderWidget extends BaseWidget {
    type: 'reminder';
    title: string;
    time: string;
    done: boolean;
    due: boolean;
    _last_reset?: string;
}
export type WeatherCondition = 'clear' | 'clouds' | 'fog' | 'rain' | 'snow' | 'storm';
export type WeatherTrend = 'up' | 'down' | 'same';
export interface WeatherForecastDay {
    label: string;
    temp: number;
}
export interface WeatherWidget extends BaseWidget {
    type: 'weather';
    city: string;
    value: string;
    unit: string;
    condition: WeatherCondition;
    is_day: boolean;
    temp_trend: WeatherTrend;
    forecast?: WeatherForecastDay[];
    last_updated?: string | null;
    interval: number;
}
export interface ClockWidget extends BaseWidget {
    type: 'clock';
    timezone?: string | null;
    use_24h: boolean;
    show_seconds: boolean;
    show_date: boolean;
}
export interface StopwatchLap {
    index: number;
    total_cs: number;
}
export interface StopwatchWidget extends BaseWidget {
    type: 'stopwatch';
    running: boolean;
    elapsed_cs: number;
    laps?: StopwatchLap[];
}
export interface BatteryWidget extends BaseWidget {
    type: 'battery';
    present: boolean;
    percent: number;
    plugged: boolean;
    time_left_min?: number | null;
}
export interface ActionPanelWidget extends BaseWidget {
    type: 'action_panel';
    plugin_id: string;
}
export type Widget = ButtonWidget | ButtonGridWidget | SliderWidget | TextWidget | TimerWidget | StatWidget | MediaPlayerWidget | HtmlWidget | SystemMonitorWidget | PomodoroWidget | ReminderWidget | WeatherWidget | ClockWidget | StopwatchWidget | BatteryWidget | ActionPanelWidget;
export declare const WIDGET_SIZE_DIMENSIONS: Record<WidgetSize, {
    cols: number;
    rows: number;
}>;
export declare const GRID_GEOMETRY: {
    readonly STAGE_WIDTH: 800;
    readonly STAGE_HEIGHT: 480;
    readonly STATUS_BAR_HEIGHT: 30;
    readonly PADDING: 10;
    readonly GAP: 10;
    readonly TOTAL_WIDTH: 780;
    readonly GRID_HEIGHT: 430;
    readonly ROWS: 4;
    readonly ROW_HEIGHT: 100;
};
export declare const SIZE_HEIGHT: Record<WidgetSize, number>;
export declare const SIZE_COL_SPAN: Record<WidgetSize, number>;
export declare function calcWidgetWidth(colSpan: number, layoutColumns: number): number;
export declare const DEFAULT_WIDGET_SIZE: Record<WidgetType, WidgetSize>;
export declare const GENERIC_WIDGET_LABELS: Record<WidgetType, string[]>;
/**
 * Título visível do widget: devolve '' quando o rótulo é o genérico do tipo
 * (o card fica sem nameplate e cede o espaço ao conteúdo).
 */
export declare function widgetTitle(type: WidgetType, label?: string | null): string;
export interface WidgetLayoutMetrics {
    size: WidgetSize;
    rows: number;
    effectiveCols: number;
    width: number;
    height: number;
    requestedScale: number;
    contentScale: number;
    primaryScale: number;
    isScaled: boolean;
    compactForScale: boolean;
}
export declare function getEffectiveWidgetCols(widget: Widget, layoutColumns: number): number;
export declare function getWidgetLayoutMetrics(widget: Widget, layoutColumns: number, uiScaleOrTheme?: number | Record<string, string>): WidgetLayoutMetrics;
export interface DeviceLayout {
    widgets: Widget[];
    columns: 2 | 3 | 4;
    rows?: number;
    theme?: Record<string, string>;
}
export type { PluginVersionState, PluginDeploymentState, PluginAssessment, PluginReviewCapability, PluginReviewProvider, PluginReviewPolicy, PluginReviewEvidence, PluginReview, PluginVersion, PluginDeployment, CatalogPackage, PluginCatalog, PluginCatalogError, ActionPackageParam, ActionPackageAction, ActionPackageCircuit, ActionPackageTraceStep, ActionPackageSnapshot, ActionPackageOrigin, ActionContract, ActionStateField, ActionSpecDocument, ActionScenarioStep, ActionScenario, ActionProposalStatus, ActionProposalSummary, ActionProposal, ActionProposalDetail, ActionCandidateStatus, ActionCandidateScenario, ActionCandidateSummary, ActionCandidateAttempt, ActionCandidateDetail } from './plugins';
export declare const DEVICE_THEME_TOKENS: Record<string, string>;
export declare const DEVICE_THEME_TOKENS_LIGHT: Record<string, string>;
export declare const DEVICE_THEME_CSS: string;
export declare function applyDeviceThemeTokens(target: HTMLElement): void;
export declare const SKIN_CSS_VARS: string;
/** Quem está usando o painel. A skin lê em `window.nexusUser` (ex.: nome no prompt). */
export interface SkinViewer {
    firstName?: string | null;
}
export declare function buildSkinSrcDoc(html: string, w: number, h: number, theme?: Record<string, string>, viewer?: SkinViewer): string;
/**
 * HTML gerado que acompanha o modo claro/escuro: pinta só com os tokens do design
 * system (var(--surface-*), var(--text-*)...) e nenhuma cor literal. Calculado a
 * partir do HTML ATIVO (não de uma marca salva), então vale para qualquer origem —
 * geração, refino, variante de tamanho — e nunca fica desatualizado. Na dúvida,
 * responde false e o widget continua escuro, como sempre foi.
 */
export declare function isThemeAdaptiveHtml(html: string | undefined): boolean;
export declare function keepsDarkSurface(widget: Widget): boolean;
