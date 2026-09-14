import type { SkinMeta } from '../widget-studio/widgetStudioState'

export type SkinLibraryPhase = 'loading' | 'ready' | 'error'

export interface SkinLibraryState {
  phase: SkinLibraryPhase
  skins: SkinMeta[]
  htmls: Record<string, string>
  previewErrors: Record<string, string>
  refreshing: boolean
  refreshError: string | null
  activeRequestId: number
  loaded: boolean
}

export type SkinLibraryAction =
  | { type: 'request'; requestId: number }
  | { type: 'success'; requestId: number; skins: SkinMeta[] }
  | { type: 'detail_request'; skinId: string }
  | { type: 'detail_success'; skinId: string; html: string }
  | { type: 'detail_failure'; skinId: string; message: string }
  | { type: 'failure'; requestId: number }
  | { type: 'delete_success'; skinId: string }

export const INITIAL_SKIN_LIBRARY_STATE: SkinLibraryState = {
  phase: 'loading',
  skins: [],
  htmls: {},
  previewErrors: {},
  refreshing: false,
  refreshError: null,
  activeRequestId: 0,
  loaded: false,
}

export function skinLibraryReducer(
  state: SkinLibraryState,
  action: SkinLibraryAction,
): SkinLibraryState {
  switch (action.type) {
    case 'request':
      return {
        ...state,
        phase: state.loaded ? 'ready' : 'loading',
        refreshing: state.loaded,
        refreshError: null,
        activeRequestId: action.requestId,
      }
    case 'success':
      if (action.requestId !== state.activeRequestId) return state
      return {
        phase: 'ready',
        skins: action.skins,
        htmls: Object.fromEntries(
          Object.entries(state.htmls).filter(([skinId]) => action.skins.some(skin => skin.id === skinId)),
        ),
        previewErrors: Object.fromEntries(
          Object.entries(state.previewErrors).filter(([skinId]) => action.skins.some(skin => skin.id === skinId)),
        ),
        refreshing: false,
        refreshError: null,
        activeRequestId: action.requestId,
        loaded: true,
      }
    case 'detail_request': {
      if (!state.skins.some(skin => skin.id === action.skinId)) return state
      const previewErrors = { ...state.previewErrors }
      delete previewErrors[action.skinId]
      return { ...state, previewErrors }
    }
    case 'detail_success': {
      if (!state.skins.some(skin => skin.id === action.skinId)) return state
      const previewErrors = { ...state.previewErrors }
      delete previewErrors[action.skinId]
      return {
        ...state,
        htmls: { ...state.htmls, [action.skinId]: action.html },
        previewErrors,
      }
    }
    case 'detail_failure':
      if (!state.skins.some(skin => skin.id === action.skinId)) return state
      return {
        ...state,
        previewErrors: { ...state.previewErrors, [action.skinId]: action.message },
      }
    case 'failure':
      if (action.requestId !== state.activeRequestId) return state
      if (state.loaded) {
        return {
          ...state,
          phase: 'ready',
          refreshing: false,
          refreshError: 'Não foi possível atualizar as skins. Dados anteriores preservados.',
        }
      }
      return {
        ...state,
        phase: 'error',
        refreshing: false,
        refreshError: null,
      }
    case 'delete_success': {
      if (!state.skins.some(skin => skin.id === action.skinId)) return state
      const htmls = { ...state.htmls }
      const previewErrors = { ...state.previewErrors }
      delete htmls[action.skinId]
      delete previewErrors[action.skinId]
      return {
        ...state,
        skins: state.skins.filter(skin => skin.id !== action.skinId),
        htmls,
        previewErrors,
      }
    }
  }
}
