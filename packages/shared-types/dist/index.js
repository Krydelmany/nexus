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
// Tamanho padrão por tipo de widget
export const DEFAULT_WIDGET_SIZE = {
    button: 'small',
    button_grid: 'large',
    stat: 'small',
    timer: 'small',
    text: 'small',
    slider: 'medium',
    media_player: 'large',
    html: 'medium',
    system_monitor: 'large',
    pomodoro: 'large',
    reminder: 'large',
    weather: 'large',
};
