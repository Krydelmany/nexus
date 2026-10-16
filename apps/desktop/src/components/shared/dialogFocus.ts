/** Seletor do que recebe foco dentro de um diálogo. */
export const DIALOG_FOCUSABLE = [
  'button:not(:disabled)',
  '[href]',
  'input:not(:disabled)',
  'select:not(:disabled)',
  'textarea:not(:disabled)',
  '[tabindex]:not([tabindex="-1"])',
].join(', ')

/**
 * Para onde o Tab deve ir para o foco nunca sair do diálogo.
 *
 * `activeIndex` é a posição do elemento focado entre os focáveis (-1 = fora da lista,
 * por exemplo o próprio painel). Devolve o índice a focar, ou `null` quando o Tab
 * normal do navegador já faz a coisa certa (meio da lista).
 */
export function trapTabTarget(count: number, activeIndex: number, shiftKey: boolean): number | null {
  if (count <= 0) return null
  if (shiftKey) return activeIndex <= 0 ? count - 1 : null
  return activeIndex === -1 || activeIndex === count - 1 ? 0 : null
}

/**
 * Pilha de diálogos abertos. Só o do topo reage a Esc e Tab: com um diálogo de
 * confirmação sobre outro (excluir perfil dentro do perfil), o Esc fecha só o de cima.
 */
const openDialogs: symbol[] = []

export function pushDialog(token: symbol): void {
  openDialogs.push(token)
}

export function removeDialog(token: symbol): void {
  const index = openDialogs.indexOf(token)
  if (index >= 0) openDialogs.splice(index, 1)
}

export function isTopDialog(token: symbol): boolean {
  return openDialogs[openDialogs.length - 1] === token
}
