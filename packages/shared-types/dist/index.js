import { NEXUS_POLAR_DEEP, NEXUS_POLAR_MAIN } from './branding.js';
export { NEXUS_LOGO_CORE, NEXUS_LOGO_POLAR, NEXUS_LOGO_POLAR_LIGHT, NEXUS_LOGO_RIBBONS, NEXUS_LOGO_VIEWBOX, NEXUS_LOGO_WORDMARK, NEXUS_LOGO_WORDMARK_VIEWBOX, NEXUS_POLAR_DEEP, NEXUS_POLAR_MAIN } from './branding.js';
// Título-sentinela do estado ocioso do media_player (espelha _IDLE_TITLE em
// services/nexus-core/plugins/media_control/plugin.py). Sem faixa ativa não
// existe capa: o layout pode guardar a última, e o card não deve exibi-la.
export const MEDIA_IDLE_TITLE = 'Nenhuma mídia ativa';
// ==========================================
// 3. Layout Structure
// ==========================================
// Dimensões de cada tamanho de widget (colunas × rows)
export const WIDGET_SIZE_DIMENSIONS = {
    small: { cols: 1, rows: 1 },
    medium: { cols: 2, rows: 1 },
    wide: { cols: 3, rows: 1 },
    full: { cols: 4, rows: 1 },
    tall: { cols: 1, rows: 2 },
    large: { cols: 2, rows: 2 },
    big: { cols: 3, rows: 2 },
    banner: { cols: 4, rows: 2 },
    column: { cols: 1, rows: 3 },
    portrait: { cols: 2, rows: 3 },
    hero: { cols: 4, rows: 3 },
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
    wide: GRID_GEOMETRY.ROW_HEIGHT, // 100
    full: GRID_GEOMETRY.ROW_HEIGHT, // 100
    tall: GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP, // 210
    large: GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP, // 210
    big: GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP, // 210
    banner: GRID_GEOMETRY.ROW_HEIGHT * 2 + GRID_GEOMETRY.GAP, // 210
    column: GRID_GEOMETRY.ROW_HEIGHT * 3 + GRID_GEOMETRY.GAP * 2, // 320
    portrait: GRID_GEOMETRY.ROW_HEIGHT * 3 + GRID_GEOMETRY.GAP * 2, // 320
    hero: GRID_GEOMETRY.ROW_HEIGHT * 3 + GRID_GEOMETRY.GAP * 2, // 320
    screen: GRID_GEOMETRY.GRID_HEIGHT, // 430 — tela cheia
};
// Span de colunas de cada size (atalho para WIDGET_SIZE_DIMENSIONS[size].cols)
export const SIZE_COL_SPAN = {
    small: WIDGET_SIZE_DIMENSIONS.small.cols,
    medium: WIDGET_SIZE_DIMENSIONS.medium.cols,
    wide: WIDGET_SIZE_DIMENSIONS.wide.cols,
    full: WIDGET_SIZE_DIMENSIONS.full.cols,
    tall: WIDGET_SIZE_DIMENSIONS.tall.cols,
    large: WIDGET_SIZE_DIMENSIONS.large.cols,
    big: WIDGET_SIZE_DIMENSIONS.big.cols,
    banner: WIDGET_SIZE_DIMENSIONS.banner.cols,
    column: WIDGET_SIZE_DIMENSIONS.column.cols,
    portrait: WIDGET_SIZE_DIMENSIONS.portrait.cols,
    hero: WIDGET_SIZE_DIMENSIONS.hero.cols,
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
    clock: 'medium',
    stopwatch: 'large',
    battery: 'small',
    action_panel: 'large',
};
// ==========================================
// Rótulos genéricos — quando o card não precisa se apresentar
// ==========================================
// O nome do TIPO ("Relógio", "Bateria", "Media Player") repetido no topo do card
// não informa nada — o visual já diz o que ele é. Rótulo CUSTOM (ex: "Remédio da
// Maria", "Beber água") continua sendo mostrado: é intenção do usuário.
export const GENERIC_WIDGET_LABELS = {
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
};
/**
 * Título visível do widget: devolve '' quando o rótulo é o genérico do tipo
 * (o card fica sem nameplate e cede o espaço ao conteúdo).
 */
export function widgetTitle(type, label) {
    const value = (label ?? '').trim();
    if (!value)
        return '';
    const generics = GENERIC_WIDGET_LABELS[type] ?? [];
    return generics.includes(value.toLowerCase()) ? '' : value;
}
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
export const DEVICE_THEME_TOKENS = {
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
    '--motion-instant': '90ms', // feedback de toque (press)
    '--motion-fast': '160ms', // hover/chip/troca de estado local
    '--motion-base': '240ms', // entrada de conteúdo, troca de dados
    '--motion-slow': '400ms', // transição de tela/painel, saída em stagger
    '--ease-out': 'cubic-bezier(0.22, 1, 0.36, 1)',
    '--ease-emphasis': 'cubic-bezier(0.16, 1, 0.3, 1)',
    '--ease-in-out': 'cubic-bezier(0.65, 0, 0.35, 1)',
};
// Modo claro do device: só o que muda em relação ao escuro. Aplicado no wrapper do
// DeviceScreen (cascateia para os widgets nativos). Skins e HTML gerado com cor fixa
// continuam escuros (ver keepsDarkSurface): foram desenhados para o fundo escuro.
// --accent-subtle/--accent-glow são redeclarados para recalcular com o novo acento.
export const DEVICE_THEME_TOKENS_LIGHT = {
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
};
// Mesmo record como texto CSS, para injetar num :root de iframe isolado (var()
// não atravessa a fronteira do iframe, a injeção precisa ser manual).
export const DEVICE_THEME_CSS = Object.entries(DEVICE_THEME_TOKENS)
    .map(([key, value]) => `${key}: ${value};`)
    .join('\n  ');
// Aplica os tokens como custom properties no elemento alvo (default: <html>).
export function applyDeviceThemeTokens(target) {
    for (const [key, value] of Object.entries(DEVICE_THEME_TOKENS)) {
        target.style.setProperty(key, value);
    }
}
// ---------------------------------------------------------------------------
// Skins HTML — documento do iframe. Fonte única para o device (render real) e o
// desktop (palco, painel lateral e prévias), para os dois mostrarem o mesmo.
// ---------------------------------------------------------------------------
// Tokens do design system + alias do system monitor — fonte única em shared-types.
export const SKIN_CSS_VARS = `${DEVICE_THEME_CSS}
  --sysmon-accent: var(--stat-cyan);`;
function themeToCss(theme) {
    if (!theme)
        return '';
    return Object.entries(theme)
        .filter(([key]) => key.startsWith('--'))
        .map(([key, value]) => `${key}: ${value};`)
        .join('\n      ');
}
// Skins também vivem em iframe. Quando um perfil amplia os tokens usados pelo
// HTML, mede o conteúdo e reduz somente o necessário para impedir clipping.
function autofitScript(w, h) {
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
</script>`;
}
// JSON dentro de <script>: escapa "<" para um nome não fechar a tag.
function viewerScript(viewer) {
    const firstName = viewer?.firstName?.trim();
    if (!firstName)
        return '';
    const json = JSON.stringify({ firstName }).replace(/</g, '\\u003c');
    return `<script>window.nexusUser = ${json};</script>`;
}
export function buildSkinSrcDoc(html, w, h, theme, viewer) {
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
</html>`;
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
].join('|'), 'i');
/**
 * HTML gerado que acompanha o modo claro/escuro: pinta só com os tokens do design
 * system (var(--surface-*), var(--text-*)...) e nenhuma cor literal. Calculado a
 * partir do HTML ATIVO (não de uma marca salva), então vale para qualquer origem —
 * geração, refino, variante de tamanho — e nunca fica desatualizado. Na dúvida,
 * responde false e o widget continua escuro, como sempre foi.
 */
export function isThemeAdaptiveHtml(html) {
    if (!html?.trim())
        return false;
    return /var\(--(?:bg|surface|text)/.test(html) && !LITERAL_COLOR.test(html);
}
// Quem continua escuro no modo claro: skins (iframe com cores próprias, desenhadas
// para o escuro) e HTML gerado com cor fixa. Os nativos — mídia e clima inclusive —
// pintam com os tokens e acompanham o modo.
export function keepsDarkSurface(widget) {
    if (widget._skin_html)
        return true;
    if (widget.type === 'html')
        return !isThemeAdaptiveHtml(widget.html);
    return false;
}
