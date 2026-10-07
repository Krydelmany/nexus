import { useEffect, useRef, useState } from 'react'
import type { DeviceLayout, ActionPayload, HtmlWidget, HtmlWidgetState, Widget } from 'shared-types'
import { GRID_GEOMETRY } from 'shared-types'
import { WidgetRenderer } from '../widgets/WidgetRenderer'
import { DeviceStatusBar } from './DeviceStatusBar'
import { DeviceIdlePanel } from './DeviceIdlePanel'
import type { ActionFeedback, ActiveProfile, ConnectionState } from '../../hooks/useDeviceController'

type DeviceScreenProps = {
  layout: DeviceLayout | null
  connection: ConnectionState
  activeProfile?: ActiveProfile
  feedback?: ActionFeedback | null
  pendingWidget?: { namespace: string } | null
  onAction: (action: ActionPayload) => void
  onConfigEdit: (widget: HtmlWidget) => void
  onHtmlStateSave: (widgetId: string, state: HtmlWidgetState) => void
}

// Card skeleton mostrado enquanto uma quick action com I/O lento (ex: weather)
// ainda não devolveu o widget real — some no próximo config_update.
// Proporções para a célula de 100px de altura (GRID_GEOMETRY.ROW_HEIGHT).
function SkeletonCard({ columns }: { columns: number }) {
  return (
    <div
      className="widget-enter"
      style={{ gridColumn: `span ${Math.min(2, columns)}`, height: '100%' }}
    >
      <div
        className="art-shimmer h-full rounded-[26px]"
        style={{ position: 'relative', background: 'var(--surface-1)', padding: '12px 14px' }}
      >
        <div style={{ width: '38%', height: 8, borderRadius: 4, background: 'var(--surface-3)' }} />
        <div style={{ width: '55%', height: 20, borderRadius: 6, background: 'var(--surface-3)', marginTop: 10 }} />
        <div style={{ display: 'flex', gap: 6, marginTop: 12 }}>
          <div style={{ flex: 1, height: 22, borderRadius: 6, background: 'var(--surface-2)' }} />
          <div style={{ flex: 1, height: 22, borderRadius: 6, background: 'var(--surface-2)' }} />
          <div style={{ flex: 1, height: 22, borderRadius: 6, background: 'var(--surface-2)' }} />
        </div>
      </div>
    </div>
  )
}

export function DeviceScreen({
  layout,
  connection,
  activeProfile,
  feedback,
  pendingWidget,
  onAction,
  onConfigEdit,
  onHtmlStateSave,
}: DeviceScreenProps) {
  const columns = layout?.columns || 2
  const rows = layout?.rows || GRID_GEOMETRY.ROWS

  // Animação de saída no "limpar tudo": quando o layout esvazia, os widgets
  // antigos ficam montados por um instante saindo em stagger (classe widget-exit)
  // antes do empty state aparecer — sem isto o grid some num corte seco.
  const [exiting, setExiting] = useState<{ widgets: Widget[], columns: number, rows: number } | null>(null)
  const prevWidgetsRef = useRef<Widget[]>([])
  const prevColumnsRef = useRef(2)
  const prevRowsRef = useRef<number>(GRID_GEOMETRY.ROWS)

  useEffect(() => {
    const current = layout?.widgets ?? []
    if (current.length === 0 && prevWidgetsRef.current.length > 0) {
      setExiting({ widgets: prevWidgetsRef.current, columns: prevColumnsRef.current, rows: prevRowsRef.current })
      const total = 380 + prevWidgetsRef.current.length * 40
      const t = setTimeout(() => setExiting(null), total)
      prevWidgetsRef.current = []
      return () => clearTimeout(t)
    }
    if (current.length > 0) {
      setExiting(null) // widgets novos chegaram no meio da saída — cancela
      prevWidgetsRef.current = current
      if (layout?.columns) prevColumnsRef.current = layout.columns
      if (layout?.rows) prevRowsRef.current = layout.rows
    }
  }, [layout])

  const isEmpty = !layout || layout.widgets.length === 0
  const showEmptyState = isEmpty && !exiting && !pendingWidget

  return (
    // theme: overrides de CSS vars do perfil ativo aplicados ao root — cascateiam para
    // todos os widgets NATIVOS via var(). (Widgets HTML em iframe recebem por injeção própria.)
    <div
      className="flex flex-col h-full"
      style={{ background: 'var(--bg)', ...((layout?.theme ?? {}) as React.CSSProperties) }}
    >

      {/* Régua de telemetria no TOPO: conexão (pela marca), perfil, relógio.
          Enquadra o conteúdo e libera a borda inferior para o toque. */}
      <DeviceStatusBar
        connection={connection}
        profile={activeProfile}
        widgetCount={layout?.widgets.length ?? 0}
        columns={columns}
        rows={rows}
      />

      {/* Widget grid — área fixa de 780×430 (GRID_GEOMETRY): a grade preenche a tela
          e NUNCA rola; p-2.5/gap-2.5 = PADDING/GAP 10px da geometria canônica */}
      <div className="flex-1 overflow-hidden p-2.5" style={{ minHeight: 0 }}>
        {showEmptyState ? (
          <DeviceIdlePanel connection={connection} />
        ) : isEmpty && exiting ? (
          // "Limpar tudo": widgets antigos saindo em stagger antes do empty state
          <div
            className="grid gap-2.5 h-full"
            style={{
              gridTemplateColumns: `repeat(${exiting.columns}, minmax(0, 1fr))`,
              gridTemplateRows: `repeat(${exiting.rows}, minmax(0, 1fr))`,
              pointerEvents: 'none',
            }}
          >
            {exiting.widgets.map((w, idx) => (
              <WidgetRenderer
                key={w.id || idx}
                widget={w}
                onAction={onAction}
                layoutColumns={exiting.columns}
                onConfigEdit={onConfigEdit}
                onHtmlStateSave={onHtmlStateSave}
                exitIndex={idx}
              />
            ))}
          </div>
        ) : (
          // rows>4 (layout legado) comprime as linhas em vez de estourar a tela
          <div
            className="grid gap-2.5 h-full"
            style={{
              gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
              gridTemplateRows: `repeat(${rows}, minmax(0, 1fr))`,
            }}
          >
            {(layout?.widgets ?? []).map((w, idx) => (
              <WidgetRenderer
                key={w.id || idx}
                widget={w}
                onAction={onAction}
                layoutColumns={columns}
                onConfigEdit={onConfigEdit}
                onHtmlStateSave={onHtmlStateSave}
                enterIndex={idx}
                theme={layout?.theme}
              />
            ))}
            {pendingWidget && <SkeletonCard columns={columns} />}
          </div>
        )}
      </div>

      {/* Toast de resultado de ação global (abrir app, webhook, macro, perfil) —
          discreto por princípio: o widget já mostrou o que mudou; aqui só entra o
          que não tem onde aparecer. key por timestamp reanima mensagens iguais. */}
      {feedback && (
        <div
          key={feedback.ts}
          className="device-toast"
          data-status={feedback.status}
          role="status"
        >
          <span className="device-toast__bar" aria-hidden="true" />
          <span className="device-toast__text">{feedback.message}</span>
        </div>
      )}
    </div>
  )
}
