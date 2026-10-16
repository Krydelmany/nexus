/**
 * Camadas de uma skin durante a troca.
 *
 * Trocar `srcDoc` de um iframe recarrega a skin num corte seco (piscada em branco).
 * Em vez disso a skin nova entra como uma camada escondida, carrega por baixo e só
 * então aparece em fade por cima da antiga; a antiga sai depois que o fade termina.
 */

export interface SkinLayer {
  key: number
  html: string
  shown: boolean
}

export const SKIN_FADE_MS = 400

export function initialLayers(html: string): SkinLayer[] {
  return [{ key: 0, html, shown: false }]
}

/** Empilha a skin nova. Camadas que nunca chegaram a aparecer são descartadas. */
export function pushLayer(layers: SkinLayer[], html: string): SkinLayer[] {
  const newest = layers[layers.length - 1]
  if (newest && newest.html === html) return layers
  const nextKey = layers.reduce((max, layer) => Math.max(max, layer.key), -1) + 1
  return [...layers.filter(layer => layer.shown), { key: nextKey, html, shown: false }]
}

export function showLayer(layers: SkinLayer[], key: number): SkinLayer[] {
  if (layers.every(layer => layer.key !== key || layer.shown)) return layers
  return layers.map(layer => (layer.key === key ? { ...layer, shown: true } : layer))
}

/** Remove as camadas abaixo da `key` (já cobertas por ela). */
export function pruneBehind(layers: SkinLayer[], key: number): SkinLayer[] {
  const index = layers.findIndex(layer => layer.key === key)
  if (index <= 0 || !layers[index].shown) return layers
  return layers.slice(index)
}
