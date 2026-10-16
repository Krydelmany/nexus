import { useEffect, useState } from 'react'
import type { Widget, WidgetSize } from 'shared-types'
import { requestWidgetResizePreview } from './widgetStudioApi'

/** Como o painel ficaria com um tamanho: o layout resultante, ou o porquê de não caber. */
export type SizePlan =
  | { status: 'ok'; widgets: Widget[] }
  | { status: 'blocked'; message: string }

export type SizePlans = Partial<Record<WidgetSize, SizePlan>>

const NO_PLANS: SizePlans = {}

/**
 * Pede ao Core a simulação de cada tamanho do widget, uma vez por mudança de layout.
 *
 * Com os planos em mãos o hover é instantâneo (nada a buscar) e os tamanhos que não
 * cabem já aparecem marcados antes do clique. Falha de transporte deixa o tamanho SEM
 * plano — desconhecido, não bloqueado — para o Core fora do ar não parecer "não cabe".
 */
export function useSizePlans(
  widgetId: string | null,
  sizes: readonly WidgetSize[],
  revision: string,
  enabled: boolean,
): SizePlans {
  const sizesKey = sizes.join(',')
  const key = `${widgetId ?? ''}|${revision}|${sizesKey}`
  const [loaded, setLoaded] = useState<{ key: string; plans: SizePlans } | null>(null)

  useEffect(() => {
    if (!enabled || !widgetId || sizesKey === '') return
    let cancelled = false

    void Promise.all(sizesKey.split(',').map(async size => {
      try {
        return [size, await requestWidgetResizePreview(widgetId, size as WidgetSize)] as const
      } catch {
        return null
      }
    })).then(entries => {
      if (cancelled) return
      const plans: SizePlans = {}
      for (const entry of entries) {
        if (entry) plans[entry[0] as WidgetSize] = entry[1]
      }
      setLoaded({ key, plans })
    })

    return () => { cancelled = true }
  }, [enabled, key, sizesKey, widgetId])

  return enabled && loaded?.key === key ? loaded.plans : NO_PLANS
}
