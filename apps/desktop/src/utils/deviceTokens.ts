/**
 * Tokens de CSS custom properties do "design system do device". A fonte única é
 * `DEVICE_THEME_TOKENS` em shared-types (o device aplica o mesmo record no :root
 * via main.tsx). Usado em dois contextos aqui no desktop, ambos precisando
 * renderizar componentes desenhados para o device:
 *
 * - `DEVICE_CSS_VARS_STYLE`: inline style em um wrapper React real — cascateia via
 *   var() para os componentes de preview do device (DeviceWidget.tsx).
 * - `DEVICE_CSS_VARS_CSS`: mesmo conteúdo como texto, para injetar num :root de
 *   iframe isolado (widgets HTML/skins, que são documentos separados — var() não
 *   atravessa a fronteira do iframe, a injeção precisa ser manual).
 */
import { DEVICE_THEME_CSS, DEVICE_THEME_TOKENS } from 'shared-types'

export const DEVICE_CSS_VARS_STYLE = DEVICE_THEME_TOKENS as React.CSSProperties

export const DEVICE_CSS_VARS_CSS = DEVICE_THEME_CSS
