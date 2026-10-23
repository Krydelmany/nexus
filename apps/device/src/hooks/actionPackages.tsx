import { createContext, useContext } from 'react'
import type { ActionPackageSnapshot } from 'shared-types'

/**
 * Estado ao vivo dos plugins de botão (action packages).
 *
 * Não vem no layout: o host empurra cada mudança pelo evento
 * 'action_package_state' (uma piscada dura 500 ms; o layout não acompanharia).
 */
export type ActionPackagesValue = {
  packages: Record<string, ActionPackageSnapshot>
  press: (pluginId: string, actionId: string, params?: Record<string, number | boolean>) => void
  reset: (pluginId: string) => void
}

const ActionPackagesContext = createContext<ActionPackagesValue>({
  packages: {},
  press: () => {},
  reset: () => {},
})

export const ActionPackagesProvider = ActionPackagesContext.Provider

export function useActionPackages(): ActionPackagesValue {
  return useContext(ActionPackagesContext)
}
