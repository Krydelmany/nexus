import { createContext, useContext } from 'react'
import type { SkinViewer } from 'shared-types'

/**
 * Quem está usando o painel, entregue às skins em `window.nexusUser`
 * (ex.: o prompt do Terminal). Vem do perfil ativo; sem perfil, a skin usa um
 * texto neutro no lugar do nome.
 */
const SkinViewerContext = createContext<SkinViewer | undefined>(undefined)

export const SkinViewerProvider = SkinViewerContext.Provider

export function useSkinViewer(): SkinViewer | undefined {
  return useContext(SkinViewerContext)
}
