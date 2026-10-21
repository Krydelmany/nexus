import type { Widget, WidgetSize } from 'shared-types'
import {
  DEFAULT_WIDGET_SIZE,
  GRID_GEOMETRY,
  SIZE_HEIGHT,
  WIDGET_SIZE_DIMENSIONS,
  calcWidgetWidth,
  getEffectiveWidgetCols,
} from 'shared-types'

/**
 * widgetForm — leitura responsiva comum dos 12 presets de tamanho.
 *
 * O WidgetRenderer não repassa métricas de layout para todos os widgets (só os que
 * precisam de largura exata recebem effectiveCols/layoutColumns). Este helper deriva
 * a forma física do card a partir de `widget.size` + colunas efetivas, para que a
 * MESMA gramática (nameplate → leitura → secundários → trilho calibrado) se adapte:
 *
 *   rows 1 → leitura única          rows 3 → instrumento com dados de apoio
 *   cols 1 → composição empilhada   cols 4 → composição horizontal larga
 *
 * `layoutColumns` default é 4 (grade canônica do Pi): quando a largura real é
 * desconhecida, assumimos a coluna mais estreita possível — degradar para menos
 * é seguro; estimar largo demais arriscaria cortar conteúdo.
 */
export type WidgetForm = {
  size: WidgetSize
  rows: number
  cols: number
  height: number
  width: number
  single: boolean
  narrow: boolean
  wide: boolean
  roomy: boolean
  stage: boolean
}

export function getWidgetForm(
  widget: Widget,
  effectiveCols?: number,
  layoutColumns: number = GRID_GEOMETRY.ROWS,
): WidgetForm {
  const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type]
  const { rows, cols: presetCols } = WIDGET_SIZE_DIMENSIONS[size]
  const cols = effectiveCols ?? getEffectiveWidgetCols(widget, layoutColumns)

  return {
    size,
    rows,
    cols,
    height: SIZE_HEIGHT[size],
    width: calcWidgetWidth(cols || presetCols, layoutColumns),
    single: rows === 1,
    narrow: cols <= 1,
    wide: cols >= 3,
    roomy: rows >= 3,
    stage: rows >= 4,
  }
}

// Escala de fontes/alvos guiada pelo perfil ativo (acessibilidade nativa).
// S multiplica pelo teto de conteúdo; P pelo orçamento do dado principal.
export const S = (px: number) => `calc(${px}px * var(--ui-scale, 1))`
export const P = (px: number) => `calc(${px}px * var(--primary-ui-scale, var(--ui-scale, 1)))`

// Tinta do card: o texto principal do tema numa opacidade. Claro no modo escuro,
// escuro no modo claro — o widget acompanha o painel em vez de fixar branco.
export const ink = (percent: number) => `color-mix(in srgb, var(--text-primary) ${percent}%, transparent)`
