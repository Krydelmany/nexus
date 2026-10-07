import { GRID_GEOMETRY } from 'shared-types'
import type { Widget } from 'shared-types'
import { columnCenter, rowCenter, widgetSpan } from './stageRulerState'

export interface StageRulerProps {
  columns: number
  selectedWidget: Widget | null
}

/**
 * Régua de calibragem — a assinatura do estúdio.
 *
 * Fica FORA do painel 800×480 (faixa no topo e à esquerda da bancada) e se
 * posiciona em % da largura/altura do painel: assim acompanha a escala do
 * preview sem nunca cobrir os widgets. As marcas acendem com a seleção.
 */
export function StageRuler({ columns, selectedWidget }: StageRulerProps) {
  const span = selectedWidget ? widgetSpan(selectedWidget, columns) : null

  return (
    <>
      <div className="stage-ruler stage-ruler--top" aria-hidden="true">
        {Array.from({ length: columns }, (_, index) => (
          <span
            key={index}
            data-active={Boolean(span && index >= span.column && index < span.column + span.columns)}
            style={{ left: `${(columnCenter(index, columns) / GRID_GEOMETRY.STAGE_WIDTH) * 100}%` }}
          >
            {index + 1}
          </span>
        ))}
      </div>
      <div className="stage-ruler stage-ruler--left" aria-hidden="true">
        {Array.from({ length: GRID_GEOMETRY.ROWS }, (_, index) => (
          <span
            key={index}
            data-active={Boolean(span && index >= span.row && index < span.row + span.rows)}
            style={{ top: `${(rowCenter(index) / GRID_GEOMETRY.STAGE_HEIGHT) * 100}%` }}
          >
            {index + 1}
          </span>
        ))}
      </div>
    </>
  )
}
