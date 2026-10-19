import { useEffect, useMemo, useRef, useState } from 'react'
import type { DeviceLayout, ActionPayload, HtmlWidget, HtmlWidgetState, Widget } from 'shared-types'
import { GRID_GEOMETRY } from 'shared-types'
import { WidgetRenderer } from '../widgets/WidgetRenderer'
import { DeviceStatusBar } from './DeviceStatusBar'
import { DeviceIdlePanel } from './DeviceIdlePanel'
import { ActivityAura } from './ActivityAura'
import { IDLE_ACTIVITY, type ActivityView } from '../../utils/activityController'
import { DEFAULT_DISPLAY, type DeviceDisplay } from '../../utils/deviceDisplay'
import { NightDim } from './NightDim'
import { SkinViewerProvider } from '../../hooks/skinViewer'
import './screen.css'
import { DEVICE_THEME_TOKENS_LIGHT } from 'shared-types'
import type { ActionFeedback, ActiveProfile, ConnectionState } from '../../hooks/useDeviceController'

type DeviceScreenProps = {
  layout: DeviceLayout | null
  connection: ConnectionState
  activeProfile?: ActiveProfile
  feedback?: ActionFeedback | null
  pendingWidget?: { namespace: string } | null
  activity?: ActivityView
  display?: DeviceDisplay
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
  activity = IDLE_ACTIVITY,
  display = DEFAULT_DISPLAY,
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

  // O anel só marca o widget que está recebendo a skin (o `kind: skin` traz o alvo).
  const ringFor = (widgetId: string) =>
    display.aura && activity.kind === 'skin' && activity.targetWidgetId === widgetId && activity.phase !== 'idle'
      ? activity.phase
      : undefined

  const isEmpty = !layout || layout.widgets.length === 0
  const showEmptyState = isEmpty && !exiting && !pendingWidget

  const firstName = activeProfile ? (activeProfile.first_name || activeProfile.name.split(',')[0].trim()) : null
  // Objeto estável: um novo a cada render recarregaria os iframes das skins.
  const skinViewer = useMemo(() => ({ firstName }), [firstName])

  return (
    // theme: overrides de CSS vars do perfil ativo aplicados ao root — cascateiam para
    // todos os widgets NATIVOS via var(). (Widgets HTML em iframe recebem por injeção própria.)
    <div
      className="flex flex-col h-full relative"
      data-mode={display.mode}
      data-background={display.background}
      style={{
        // Modo claro só troca os tokens; o tema do perfil (acessibilidade) vem por cima.
        ...(display.mode === 'light' ? DEVICE_THEME_TOKENS_LIGHT : {}),
        // backgroundColor (não o atalho `background`) para o estilo de fundo do CSS somar a imagem.
        backgroundColor: 'var(--bg)',
        colorScheme: display.mode,
        ...((layout?.theme ?? {}) as React.CSSProperties),
      } as React.CSSProperties}
    >

      {/* Régua de telemetria no TOPO: conexão (pela marca), perfil, relógio.
          Enquadra o conteúdo e libera a borda inferior para o toque. */}
      <DeviceStatusBar
        connection={connection}
        profile={activeProfile}
        widgetCount={layout?.widgets.length ?? 0}
        columns={columns}
        rows={rows}
        busy={activity.phase === 'working'}
      />

      {/* Widget grid — área fixa de 780×430 (GRID_GEOMETRY): a grade preenche a tela
          e NUNCA rola; p-2.5/gap-2.5 = PADDING/GAP 10px da geometria canônica */}
      <SkinViewerProvider value={skinViewer}>
      <div className="flex-1 overflow-hidden p-2.5" style={{ minHeight: 0 }}>
        {showEmptyState ? (
          <DeviceIdlePanel
            connection={connection}
            name={firstName}
          />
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
                activityRing={ringFor(w.id)}
                mode={display.mode}
              />
            ))}
            {pendingWidget && <SkeletonCard columns={columns} />}
          </div>
        )}
      </div>
      </SkinViewerProvider>

      {/* Aura: a tela inteira respira enquanto o Nexus trabalha. Fica sobre a grade e
          sob os modais; não captura toque. */}
      {display.aura && <ActivityAura view={activity} />}
      {display.nightDim && <NightDim />}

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
