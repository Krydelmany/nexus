// ==========================================
// 1. Core Config & Payloads
// ==========================================
// ==========================================
// 3. Layout Structure
// ==========================================
// Dimensões de cada tamanho de widget (colunas × rows)
export const WIDGET_SIZE_DIMENSIONS = {
    small: { cols: 1, rows: 1 },
    medium: { cols: 2, rows: 1 },
    tall: { cols: 1, rows: 2 },
    large: { cols: 2, rows: 2 },
    full: { cols: 4, rows: 1 },
    screen: { cols: 4, rows: 4 }, // ocupa todas as colunas e linhas — modo foco de tela cheia
};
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
    PADDING: 10, // padding do grid em cada lado
    GAP: 10, // gap entre células (colunas e linhas)
    TOTAL_WIDTH: 780, // STAGE_WIDTH − 2×PADDING
    GRID_HEIGHT: 430, // STAGE_HEIGHT − STATUS_BAR_HEIGHT − 2×PADDING
    ROWS: 4, // linhas fixas — a grade preenche a tela e nunca rola
    ROW_HEIGHT: 100, // (GRID_HEIGHT − 3×GAP) / ROWS
};
// Altura real em px de cada size (N linhas somam os gaps intermediários)
export const SIZE_HEIGHT = {
    small: GRID_GEOMETRY.ROW_HEIGHT, // 100
    medium: GRID_GEOMETRY.ROW_HEIGHT, // 100
    tall: GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP, // 210
    large: GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP, // 210
    full: GRID_GEOMETRY.ROW_HEIGHT, // 100
    screen: GRID_GEOMETRY.GRID_HEIGHT, // 430 — tela cheia
};
// Span de colunas de cada size (atalho para WIDGET_SIZE_DIMENSIONS[size].cols)
export const SIZE_COL_SPAN = {
    small: WIDGET_SIZE_DIMENSIONS.small.cols,
    medium: WIDGET_SIZE_DIMENSIONS.medium.cols,
    tall: WIDGET_SIZE_DIMENSIONS.tall.cols,
    large: WIDGET_SIZE_DIMENSIONS.large.cols,
    full: WIDGET_SIZE_DIMENSIONS.full.cols,
    screen: WIDGET_SIZE_DIMENSIONS.screen.cols,
};
// Largura real em px de um widget dado o span e o nº de colunas do grid
export function calcWidgetWidth(colSpan, layoutColumns) {
    const { TOTAL_WIDTH, GAP } = GRID_GEOMETRY;
    const colWidth = (TOTAL_WIDTH - (layoutColumns - 1) * GAP) / layoutColumns;
    return Math.round(colSpan * colWidth + (colSpan - 1) * GAP);
}
// Tamanho padrão por tipo de widget
export const DEFAULT_WIDGET_SIZE = {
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
};
const CONTENT_SCALE_CAP_BY_ROWS = {
    1: 1.08,
    2: 1.15,
    3: 1.22,
    4: 1.3,
};
const PRIMARY_SCALE_CAP_BY_ROWS = {
    1: 1.15,
    2: 1.25,
    3: 1.3,
    4: 1.3,
};
function parseUiScale(value) {
    const parsed = Number.parseFloat(value ?? '1');
    return Number.isFinite(parsed) && parsed >= 1 ? parsed : 1;
}
export function getEffectiveWidgetCols(widget, layoutColumns) {
    const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type];
    const { cols } = WIDGET_SIZE_DIMENSIONS[size];
    const startCol = widget.gridColumn ?? 0;
    const maxSpan = layoutColumns - startCol;
    return Math.min(cols, maxSpan > 0 ? maxSpan : layoutColumns);
}
export function getWidgetLayoutMetrics(widget, layoutColumns, uiScaleOrTheme = 1) {
    const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type];
    const { rows } = WIDGET_SIZE_DIMENSIONS[size];
    const effectiveCols = getEffectiveWidgetCols(widget, layoutColumns);
    const requestedScale = typeof uiScaleOrTheme === 'number'
        ? Math.max(1, uiScaleOrTheme)
        : parseUiScale(uiScaleOrTheme['--ui-scale']);
    const rowKey = Math.max(1, Math.min(rows, 4));
    const contentScale = widget.type === 'html'
        ? requestedScale
        : Math.min(requestedScale, CONTENT_SCALE_CAP_BY_ROWS[rowKey]);
    const primaryScale = widget.type === 'html'
        ? requestedScale
        : Math.min(requestedScale, PRIMARY_SCALE_CAP_BY_ROWS[rowKey]);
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
    };
}
