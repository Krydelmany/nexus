import type { DeviceLayout, HtmlWidgetState, JsonValue } from 'shared-types'

// O backend repete e impõe este limite; a checagem no device evita tráfego e
// serialização desnecessários, mas nunca é a fronteira de segurança canônica.
export const MAX_HTML_WIDGET_STATE_BYTES = 128 * 1024
const MAX_HTML_WIDGET_STATE_DEPTH = 12
const MAX_HTML_WIDGET_STATE_NODES = 10_000

export function htmlWidgetStatesEqual(
  left: HtmlWidgetState | undefined,
  right: HtmlWidgetState,
): boolean {
  try {
    return JSON.stringify(left ?? {}) === JSON.stringify(right)
  } catch {
    return false
  }
}

export function mergePendingHtmlWidgetStates(
  layout: DeviceLayout,
  pendingStates: ReadonlyMap<string, HtmlWidgetState>,
): DeviceLayout {
  if (pendingStates.size === 0) return layout

  let changed = false
  const widgets = layout.widgets.map(widget => {
    if (widget.type !== 'html') return widget
    const pendingState = pendingStates.get(widget.id)
    if (!pendingState || htmlWidgetStatesEqual(widget._state, pendingState)) return widget
    changed = true
    return { ...widget, _state: pendingState }
  })

  return changed ? { ...layout, widgets } : layout
}

export function normalizeHtmlWidgetState(value: unknown): HtmlWidgetState | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null

  let nodes = 0
  const isJsonValue = (candidate: unknown, depth: number): candidate is JsonValue => {
    nodes += 1
    if (nodes > MAX_HTML_WIDGET_STATE_NODES || depth > MAX_HTML_WIDGET_STATE_DEPTH) {
      return false
    }
    if (candidate === null || typeof candidate === 'string' || typeof candidate === 'boolean') {
      return true
    }
    if (typeof candidate === 'number') return Number.isFinite(candidate)
    if (Array.isArray(candidate)) {
      return candidate.every(item => isJsonValue(item, depth + 1))
    }
    if (typeof candidate === 'object') {
      return Object.entries(candidate).every(([, item]) => isJsonValue(item, depth + 1))
    }
    return false
  }

  if (!isJsonValue(value, 0)) return null

  try {
    const encoded = JSON.stringify(value)
    if (new TextEncoder().encode(encoded).byteLength > MAX_HTML_WIDGET_STATE_BYTES) return null
    return JSON.parse(encoded) as HtmlWidgetState
  } catch {
    return null
  }
}
