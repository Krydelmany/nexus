import type { Widget, WidgetSize } from 'shared-types'

export type StudioTab = 'device' | 'catalog'
/** Abas da rail esquerda do estúdio: catálogo de widgets ou biblioteca de skins. */
export type StudioLibraryTab = 'widgets' | 'skins'
export type SkinWidgetType = 'media_player' | 'system_monitor' | 'button_grid'
export type SkinFilterKey = 'all' | 'compatible' | SkinWidgetType

export interface StoredSkinMeta {
  id: string
  name: string
  widget_type: SkinWidgetType
  created_at: string
  updated_at?: string
  description?: string
}

export interface SkinMeta extends StoredSkinMeta {
  html_length: number
}

const SKINNABLE_TYPES = new Set<Widget['type']>(['media_player', 'system_monitor', 'button_grid'])

export function isSkinnableWidget(widget: Widget | null | undefined): boolean {
  return Boolean(widget && SKINNABLE_TYPES.has(widget.type))
}

export function reconcileSelectedWidgetId(currentId: string | null, widgets: Widget[]): string | null {
  if (currentId && widgets.some(widget => widget.id === currentId)) return currentId
  return widgets[0]?.id ?? null
}

/**
 * Alvo das skins: por padrão segue a seleção do inspetor; o usuário pode fixar
 * outro widget ou limpar o alvo (biblioteca completa) explicitamente.
 * `undefined` = seguir a seleção; `null` = sem alvo; string = alvo fixo.
 */
export function resolveSkinsTarget(
  override: string | null | undefined,
  selectedWidget: Widget | null,
  widgets: Widget[],
): Widget | null {
  if (override === undefined) return selectedWidget
  if (override === null) return null
  return widgets.find(widget => widget.id === override) ?? null
}

export function filterSkins(skins: SkinMeta[], target: Widget | null, filter: SkinFilterKey): SkinMeta[] {
  if (filter === 'all' || (filter === 'compatible' && !isSkinnableWidget(target))) return skins
  const widgetType = filter === 'compatible' ? target?.type : filter
  return skins.filter(skin => skin.widget_type === widgetType)
}

export function layoutConfirmsWidgetSize(widgets: Widget[], widgetId: string, size: WidgetSize): boolean {
  return widgets.some(widget => widget.id === widgetId && widget.size === size)
}

/** Janela em que o segundo clique confirma uma ação destrutiva (ex.: limpar painel). */
export const CLEAR_CONFIRM_WINDOW_MS = 3000

export interface ConfirmationStep {
  /** Estado da confirmação depois deste clique. */
  armed: boolean
  /** true = executar a ação agora; false = só armar (primeiro clique). */
  run: boolean
}

/**
 * Confirmação em dois passos para ações destrutivas: o primeiro clique arma, o
 * segundo executa. Dono único por UI — antes o estúdio E o hook armavam, então a
 * limpeza só acontecia no terceiro clique (e o estúdio mandava um sucesso falso
 * no clique do meio).
 */
export function confirmationStep(armed: boolean): ConfirmationStep {
  return armed ? { armed: false, run: true } : { armed: true, run: false }
}

/**
 * Assinatura do layout usada para saber quando reconsultar o histórico no backend.
 * Muda em QUALQUER alteração (mover, redimensionar, skin), não só quando a
 * contagem de widgets muda — usar a contagem deixava o botão "Desfazer" preso
 * em zero depois de um move.
 *
 * Só entram campos ESTRUTURAIS. Estado de tick (segundos do relógio, CPU,
 * cronômetro) chega a cada segundo; com ele na assinatura, o estúdio
 * reconsultava histórico e prévias de tamanho a cada tick e o inspetor
 * esvaziava e reanimava sem parar.
 */
const STRUCTURAL_WIDGET_FIELDS = [
  'id', 'type', 'size', 'gridColumn', 'gridRow', 'label',
  'html', '_skin_html', '_config', '_style', '_html_variant_active',
] as const

export function layoutRevision(widgets: Widget[]): string {
  return JSON.stringify(widgets.map(widget => {
    const fields = widget as unknown as Record<string, unknown>
    return STRUCTURAL_WIDGET_FIELDS.map(field => fields[field] ?? null)
  }))
}

export type PendingLayoutConfirmation = {
  key: string
  confirmation: Promise<void>
}

type ManagedLayoutConfirmation = PendingLayoutConfirmation & {
  matches: (widgets: Widget[], columns: number) => boolean
  resolve: () => void
  reject: (error: Error) => void
  settled: boolean
  timer?: ReturnType<typeof setTimeout>
}

export type LayoutConfirmationManager = {
  begin: (key: string, matches: (widgets: Widget[], columns: number) => boolean) => PendingLayoutConfirmation | null
  confirm: (widgets: Widget[], columns: number) => void
  cancel: (pending: PendingLayoutConfirmation, error: Error) => void
  finish: (pending: PendingLayoutConfirmation) => void
  cancelAll: (error: Error) => void
  isCurrent: (pending: PendingLayoutConfirmation) => boolean
}

export function createLayoutConfirmationManager(): LayoutConfirmationManager {
  const pendingByKey = new Map<string, ManagedLayoutConfirmation>()

  const isCurrent = (pending: PendingLayoutConfirmation): pending is ManagedLayoutConfirmation => (
    pendingByKey.get(pending.key) === pending
  )

  const cancel = (pending: PendingLayoutConfirmation, error: Error) => {
    if (!isCurrent(pending) || pending.settled) return
    pending.settled = true
    if (pending.timer) clearTimeout(pending.timer)
    pending.reject(error)
  }

  return {
    begin(key, matches) {
      if (pendingByKey.has(key)) return null
      let resolve: () => void = () => undefined
      let reject: (error: Error) => void = () => undefined
      const confirmation = new Promise<void>((resolvePromise, rejectPromise) => {
        resolve = resolvePromise
        reject = rejectPromise
      })
      const pending: ManagedLayoutConfirmation = {
        key,
        matches,
        confirmation,
        resolve,
        reject,
        settled: false,
      }
      pending.timer = setTimeout(() => {
        cancel(pending, new Error('O Nexus Core respondeu, mas o device não confirmou a alteração.'))
      }, 5_000)
      pendingByKey.set(key, pending)
      return pending
    },
    confirm(widgets, columns) {
      for (const pending of pendingByKey.values()) {
        if (pending.settled || !pending.matches(widgets, columns)) continue
        pending.settled = true
        if (pending.timer) clearTimeout(pending.timer)
        pending.resolve()
      }
    },
    cancel,
    finish(pending) {
      if (!isCurrent(pending)) return
      if (pending.timer) clearTimeout(pending.timer)
      pendingByKey.delete(pending.key)
    },
    cancelAll(error) {
      for (const pending of pendingByKey.values()) cancel(pending, error)
      pendingByKey.clear()
    },
    isCurrent,
  }
}

export async function awaitSocketConfirmedLayout<T>(
  manager: LayoutConfirmationManager,
  pending: PendingLayoutConfirmation,
  request: Promise<T>,
): Promise<T> {
  try {
    const [response] = await Promise.all([request, pending.confirmation])
    return response
  } finally {
    manager.cancel(pending, new Error('Alteração interrompida.'))
    if (manager.isCurrent(pending)) manager.finish(pending)
  }
}

export type PendingResizeConfirmation = {
  widgetId: string
  size: WidgetSize
  confirmation: Promise<void>
}

type ManagedResizeConfirmation = PendingResizeConfirmation & {
  resolve: () => void
  reject: (error: Error) => void
  settled: boolean
  timer?: ReturnType<typeof setTimeout>
}

export type ResizeConfirmationManager = {
  begin: (widgetId: string, size: WidgetSize) => PendingResizeConfirmation | null
  confirm: (widgets: Widget[]) => void
  cancel: (pending: PendingResizeConfirmation, error: Error) => void
  finish: (pending: PendingResizeConfirmation) => void
  cancelAll: (error: Error) => void
  hasPending: (widgetId: string) => boolean
  isCurrent: (pending: PendingResizeConfirmation) => boolean
}

export function createResizeConfirmationManager(): ResizeConfirmationManager {
  const pendingByWidget = new Map<string, ManagedResizeConfirmation>()

  const isCurrent = (pending: PendingResizeConfirmation): pending is ManagedResizeConfirmation => (
    pendingByWidget.get(pending.widgetId) === pending
  )

  const cancel = (pending: PendingResizeConfirmation, error: Error) => {
    if (!isCurrent(pending) || pending.settled) return
    pending.settled = true
    if (pending.timer) clearTimeout(pending.timer)
    pending.reject(error)
  }

  return {
    begin(widgetId, size) {
      if (pendingByWidget.has(widgetId)) return null

      let resolve: () => void = () => undefined
      let reject: (error: Error) => void = () => undefined
      const confirmation = new Promise<void>((resolvePromise, rejectPromise) => {
        resolve = resolvePromise
        reject = rejectPromise
      })
      const pending: ManagedResizeConfirmation = {
        widgetId,
        size,
        confirmation,
        resolve,
        reject,
        settled: false,
      }
      pending.timer = setTimeout(() => {
        cancel(pending, new Error('O backend respondeu, mas o device não confirmou o novo tamanho.'))
      }, 5_000)
      pendingByWidget.set(widgetId, pending)
      return pending
    },
    confirm(widgets) {
      for (const pending of pendingByWidget.values()) {
        if (pending.settled || !layoutConfirmsWidgetSize(widgets, pending.widgetId, pending.size)) continue
        pending.settled = true
        if (pending.timer) clearTimeout(pending.timer)
        pending.resolve()
      }
    },
    cancel,
    finish(pending) {
      if (!isCurrent(pending)) return
      if (pending.timer) clearTimeout(pending.timer)
      pendingByWidget.delete(pending.widgetId)
    },
    cancelAll(error) {
      for (const pending of pendingByWidget.values()) cancel(pending, error)
      pendingByWidget.clear()
    },
    hasPending(widgetId) {
      return pendingByWidget.has(widgetId)
    },
    isCurrent,
  }
}

export async function awaitSocketConfirmedResize<T>(
  manager: ResizeConfirmationManager,
  pending: PendingResizeConfirmation,
  request: Promise<T>,
): Promise<T> {
  try {
    const [response] = await Promise.all([request, pending.confirmation])
    return response
  } finally {
    manager.cancel(pending, new Error('Redimensionamento interrompido.'))
    if (manager.isCurrent(pending)) {
      await request.catch(() => undefined)
      manager.finish(pending)
    }
  }
}
