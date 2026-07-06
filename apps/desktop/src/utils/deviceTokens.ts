/**
 * Fonte única dos tokens de CSS custom properties do "design system do device"
 * (espelha o :root de apps/device/src/index.css). Usado em dois contextos aqui no
 * desktop, ambos precisando renderizar componentes desenhados para o device:
 *
 * - `DEVICE_CSS_VARS_STYLE`: inline style em um wrapper React real — cascateia via
 *   var() para os componentes de preview do device (DeviceWidget.tsx), que dependem
 *   dessas variáveis mas não existem em lugar nenhum do app desktop desde que o
 *   :root antigo do index.css foi removido na migração para o tema em JS (mono/glass).
 * - `DEVICE_CSS_VARS_CSS`: mesmo conteúdo como texto, para injetar num :root de
 *   iframe isolado (widgets HTML/skins, que são documentos separados — var() não
 *   atravessa a fronteira do iframe, a injeção precisa ser manual).
 *
 * `--spotify-green-dim` não existe nem no device real (usado por engano em
 * DeviceWidget.tsx) — valor razoável adicionado aqui para não ficar indefinido.
 */

const DEVICE_TOKENS: Record<string, string> = {
  '--bg': '#111113',
  '--surface-1': '#1a1a1d',
  '--surface-2': '#232326',
  '--surface-3': '#2d2d31',
  '--border': '#2d2d31',
  '--border-hover': '#3d3d42',

  '--text-primary': '#ececef',
  '--text-secondary': '#a0a0a8',
  '--text-tertiary': '#6b6b73',
  '--text-disabled': '#4a4a52',

  '--accent': '#7c6ef0',
  '--accent-subtle': 'rgba(124, 110, 240, 0.08)',
  '--accent-glow': 'rgba(124, 110, 240, 0.15)',

  '--timer-orange': '#F59E0B',
  '--cpu-blue': '#3B82F6',
  '--stat-cyan': '#22D3EE',
  '--spotify-green': '#1DB954',
  '--spotify-green-dim': 'rgba(29, 185, 84, 0.15)',
  '--success': '#22C55E',
  '--error': '#EF4444',

  '--ios-blue': '#0A84FF',
  '--ios-blue-light': '#5AC8FA',

  '--font-sans': "'Outfit', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
  '--font-mono': "'JetBrains Mono', 'Fira Code', monospace",
}

export const DEVICE_CSS_VARS_STYLE = DEVICE_TOKENS as React.CSSProperties

export const DEVICE_CSS_VARS_CSS = Object.entries(DEVICE_TOKENS)
  .map(([k, v]) => `${k}: ${v};`)
  .join('\n  ')
