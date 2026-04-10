import type React from 'react'
import { useState } from 'react'
import type { WidgetType, WidgetSize } from 'shared-types'
import { DeviceWidget } from '../widgets/DeviceWidget'
import { DynamicPluginReviewModal } from '../widgets/DynamicPluginReviewModal'

const DEFAULT_WIDGET_SIZE: Record<WidgetType, WidgetSize> = {
  button: 'small', stat: 'small', timer: 'small',
  text: 'small', slider: 'medium', media_player: 'medium',
}
const WIDGET_SIZE_DIMENSIONS: Record<WidgetSize, { cols: number; rows: number }> = {
  small:  { cols: 1, rows: 1 },
  medium: { cols: 2, rows: 1 },
  tall:   { cols: 1, rows: 2 },
  large:  { cols: 2, rows: 2 },
  full:   { cols: 4, rows: 1 },
}
import { PLUGINS, SUGGESTIONS, type PendingWidget, type QuickAction, type WidgetData } from '../../types/desktop'

type RightPanelProps = {
  pendingActions: PendingWidget[]
  approveAction: (id: string, approved: boolean) => Promise<void>
  deviceWidgets: WidgetData[]
  clearAllWidgets: () => Promise<void>
  clearConfirm: boolean
  connected: boolean
  handleQuickAction: (qa: QuickAction) => Promise<void>
  isGenerating: boolean
  onRegenerate: (feedback: string) => void
}

export function RightPanel({
  pendingActions,
  approveAction,
  deviceWidgets,
  clearAllWidgets,
  clearConfirm,
  connected,
  handleQuickAction,
  isGenerating,
  onRegenerate,
}: RightPanelProps) {
  const [modalActionId, setModalActionId] = useState<string | null>(null)
  const activeModalAction = pendingActions.find(a => a.id === modalActionId) ?? null

  return (
    <div className="flex-1 flex flex-col overflow-y-auto nexus-scroll min-w-0">
      {pendingActions.length > 0 && (
        <div className="px-8 pt-4">
          {pendingActions.map(action => {
            if (action.isDynamic) {
              // Card especial para widgets dinâmicos — abre modal de revisão de código
              return (
                <div key={action.id} className="flex items-center gap-3 px-4 py-3 rounded-xl border mb-2" style={{ background: 'var(--surface-1)', borderColor: 'var(--border)' }}>
                  <span className="w-2 h-2 rounded-full bg-violet-500 shrink-0 animate-pulse" />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="text-sm truncate" style={{ color: 'var(--text-secondary)' }}>{action.actionName}</div>
                    <div className="text-[11px]" style={{ color: 'var(--text-disabled)' }}>Requer revisão de código</div>
                  </div>
                  <button
                    onClick={() => setModalActionId(action.id)}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium transition-colors"
                    style={{ background: 'rgba(139,92,246,0.15)', border: '1px solid rgba(139,92,246,0.3)', color: '#a78bfa' }}
                  >
                    Ver código →
                  </button>
                  <button
                    onClick={() => approveAction(action.id, false)}
                    className="px-2 py-1.5 rounded-lg text-xs hover:text-red-400 transition-colors"
                    style={{ color: 'var(--text-disabled)' }}
                  >
                    ✕
                  </button>
                </div>
              )
            }

            const opDotColor: Record<string, string> = {
              add_widget: 'bg-green-500',
              update_widget: 'bg-blue-500',
              remove_widget: 'bg-red-500',
              reorder_widget: 'bg-purple-500',
            }
            const dotColor = action.operation ? (opDotColor[action.operation] ?? 'bg-amber-500') : 'bg-amber-500'
            return (
              <div key={action.id} className="flex items-center gap-3 px-4 py-3 rounded-xl border mb-2" style={{ background: 'var(--surface-1)', borderColor: 'var(--border)' }}>
                <span className={`w-2 h-2 rounded-full ${dotColor} shrink-0 animate-pulse`} />
                <span className="text-sm flex-1 truncate" style={{ color: 'var(--text-secondary)' }}>{action.actionName}</span>
                <button
                  onClick={() => approveAction(action.id, true)}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium bg-green-600/20 text-green-400 hover:bg-green-600/30 transition-colors"
                >
                  ✓ Aprovar
                </button>
                <button
                  onClick={() => approveAction(action.id, false)}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium hover:text-red-400 transition-colors"
                  style={{ color: 'var(--text-disabled)' }}
                >
                  ✕
                </button>
              </div>
            )
          })}

          {/* Modal de revisão de código dinâmico */}
          {activeModalAction?.isDynamic && (
            <DynamicPluginReviewModal
              action={activeModalAction}
              onApprove={() => { approveAction(activeModalAction.id, true); setModalActionId(null) }}
              onReject={() => { approveAction(activeModalAction.id, false); setModalActionId(null) }}
              onRegenerate={(fb) => { onRegenerate(fb); setModalActionId(null) }}
            />
          )}
        </div>
      )}

      <div className="flex-1 flex flex-col justify-start items-center px-8 py-6 gap-2">
        {deviceWidgets.length > 0 && (
          <div className="w-[560px] flex justify-end">
            <button
              onClick={clearAllWidgets}
              className="px-2.5 py-1 rounded-lg text-[11px] border transition-colors"
              style={clearConfirm
                ? { background: 'rgba(239,68,68,0.15)', borderColor: 'rgba(239,68,68,0.4)', color: '#f87171' }
                : { background: 'transparent', borderColor: 'var(--border)', color: 'var(--text-disabled)' }
              }
            >
              {clearConfirm ? 'Confirmar limpeza' : 'Limpar tudo'}
            </button>
          </div>
        )}

        <div className="w-[560px] rounded-3xl p-2.5 relative shrink-0"
          style={{
            background: '#131315',
            border: '1.5px solid rgba(255,255,255,0.06)',
            boxShadow: '0 1px 2px rgba(0,0,0,0.3), 0 4px 16px rgba(0,0,0,0.25), 0 12px 40px rgba(0,0,0,0.2), inset 0 1px 0 rgba(255,255,255,0.04)'
          }}
        >
          <div className="absolute -bottom-px left-1/2 -translate-x-1/2 h-0.5 rounded-full animate-led-breath" style={{ background: 'var(--accent)', width: 60 }} />

          <div className="rounded-2xl overflow-hidden" style={{ background: '#0c0c0e', border: '1px solid #1a1a1e' }}>
            <div className="h-[340px] overflow-y-auto overflow-x-hidden p-2.5 nexus-scroll">
              <div className="grid gap-2" style={{ gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' }}>
                {deviceWidgets.length === 0 ? (
                  <div className="col-span-2 flex items-center justify-center h-[300px] text-center">
                    <div>
                      <div className="text-2xl mb-2">📱</div>
                      <p className="text-xs" style={{ color: 'var(--text-disabled)' }}>Nenhum widget ativo</p>
                      <p className="text-[10px] mt-1" style={{ color: 'var(--text-disabled)' }}>Converse com a IA para criar widgets</p>
                    </div>
                  </div>
                ) : (
                  deviceWidgets.map(widget => {
                    const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small'
                    const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
                    const clampedCols = Math.min(cols, 2)
                    const spanStyle: React.CSSProperties = {}
                    if (widget.gridColumn !== undefined && widget.gridRow !== undefined) {
                      spanStyle.gridColumn = `${widget.gridColumn + 1} / span ${clampedCols}`
                      spanStyle.gridRow = `${widget.gridRow + 1} / span ${rows}`
                    } else {
                      if (clampedCols > 1) spanStyle.gridColumn = `span ${clampedCols}`
                      if (rows > 1) spanStyle.gridRow = `span ${rows}`
                    }
                    return (
                      <div key={widget.id} style={spanStyle}>
                        <DeviceWidget widget={widget} />
                      </div>
                    )
                  })
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="flex justify-center px-8">
        <div className="flex items-center gap-4 text-[11px] py-2" style={{ color: 'var(--text-disabled)' }}>
          <div className="flex items-center gap-1.5">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><rect x="4" y="4" width="16" height="16" rx="2" /><rect x="9" y="9" width="6" height="6" /></svg>
            <span>Raspberry Pi 4</span>
          </div>
          <span style={{ color: 'var(--surface-3)' }}>·</span>
          <span>LCD 7" · USB-C</span>
          <span style={{ color: 'var(--surface-3)' }}>·</span>
          <div className="flex items-center gap-1.5">
            <span className="w-1 h-1 rounded-full" style={{ background: connected ? 'var(--success)' : 'var(--error)' }} />
            <span>{connected ? '1.2ms' : 'offline'}</span>
          </div>
        </div>
      </div>

      <div className="px-8 py-1.5 shrink-0">
        <div className="flex gap-2 overflow-x-auto pb-0.5" style={{ scrollbarWidth: 'none' }}>
          {SUGGESTIONS.map((s, i) => (
            <button
              key={i}
              onClick={() => handleQuickAction(s.quickAction)}
              disabled={isGenerating}
              className="suggestion-chip flex items-center gap-2 px-3.5 py-2 rounded-xl border whitespace-nowrap shrink-0 text-left"
              style={{ background: 'var(--surface-1)', borderColor: 'var(--border)' }}
            >
              <span className="text-sm">{s.icon}</span>
              <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>{s.text}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="flex items-center gap-5 px-8 py-1 shrink-0">
        <span className="text-[10px] font-medium uppercase tracking-widest shrink-0" style={{ color: 'var(--text-disabled)' }}>Plugins</span>
        <div className="flex gap-1.5 flex-wrap">
          {PLUGINS.map((p, i) => (
            <div key={i} className="flex items-center gap-1.5 px-2 py-0.5 rounded-md border text-[11px]" style={{ background: 'rgba(255,255,255,0.02)', borderColor: 'var(--border)', color: 'var(--text-tertiary)' }}>
              <span className={`w-1.5 h-1.5 rounded-full ${p.color}`} />
              {p.name}
            </div>
          ))}
        </div>
      </div>

      <footer className="py-1.5 px-6 text-center text-[11px] border-t mt-auto shrink-0" style={{ borderColor: 'var(--border)', color: 'var(--text-disabled)', background: 'var(--bg)' }}>
        Nexus - TCC
      </footer>
    </div>
  )
}