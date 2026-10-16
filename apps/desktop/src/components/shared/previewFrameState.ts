/**
 * Troca de documento de uma prévia em iframe sem piscar.
 *
 * Trocar o `srcDoc` de um iframe descarta o documento na hora e o quadro fica vazio até o
 * novo carregar. Aqui o documento novo vira um SEGUNDO iframe por cima: o atual continua
 * visível até o novo terminar de carregar, e só então os dois se cruzam (fade).
 */

export interface PreviewFrameDoc {
  key: number
  srcDoc: string
  /** O documento já carregou (e pode aparecer). */
  loaded: boolean
}

export interface PreviewFrameState {
  /** Do mais antigo ao mais novo; o último é o que a prévia deveria estar mostrando. */
  docs: PreviewFrameDoc[]
  nextKey: number
}

export type PreviewFrameAction =
  | { type: 'doc'; srcDoc: string }
  | { type: 'loaded'; key: number }
  | { type: 'settle' }

export function initialPreviewFrameState(srcDoc: string): PreviewFrameState {
  return { docs: [{ key: 0, srcDoc, loaded: false }], nextKey: 1 }
}

export function previewFrameReducer(state: PreviewFrameState, action: PreviewFrameAction): PreviewFrameState {
  switch (action.type) {
    case 'doc': {
      const newest = state.docs[state.docs.length - 1]
      if (newest.srcDoc === action.srcDoc) return state
      // O que ainda não carregou nunca chegou a aparecer: só vale o pedido mais novo.
      const shown = state.docs.filter(doc => doc.loaded).slice(-1)
      return {
        docs: [...shown, { key: state.nextKey, srcDoc: action.srcDoc, loaded: false }],
        nextKey: state.nextKey + 1,
      }
    }
    case 'loaded':
      return {
        ...state,
        docs: state.docs.map(doc => (doc.key === action.key ? { ...doc, loaded: true } : doc)),
      }
    case 'settle': {
      // Fade terminado: o documento antigo, já coberto, sai.
      const newest = state.docs[state.docs.length - 1]
      return state.docs.length > 1 && newest.loaded ? { ...state, docs: [newest] } : state
    }
  }
}

/** O documento que a pessoa está vendo agora: o mais novo que já carregou. */
export function visiblePreviewDoc(state: PreviewFrameState): PreviewFrameDoc | undefined {
  for (let index = state.docs.length - 1; index >= 0; index -= 1) {
    if (state.docs[index].loaded) return state.docs[index]
  }
  return undefined
}
