import { useClock } from '../../hooks/useClock'
import { isNightTime } from '../../utils/deviceDisplay'

/**
 * Das 22h às 6h, uma camada escura por cima da tela deixa o painel menos claro
 * num quarto escuro. Fica num componente próprio: o relógio aqui não re-renderiza
 * a grade de widgets. Não captura toque.
 */
export function NightDim({ now }: { now?: Date }) {
  const live = useClock()
  const night = isNightTime(now ?? live)
  return <div className="night-dim" data-active={night || undefined} aria-hidden="true" />
}
