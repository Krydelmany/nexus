import { useEffect, useState } from 'react'
import type { TextWidget as TextWidgetData } from 'shared-types'
import { widgetTitle } from 'shared-types'
import { CalibrationRail, Nameplate, WidgetEmpty } from './InstrumentParts'
import { S, P, getWidgetForm } from './widgetForm'

type TextWidgetExtended = TextWidgetData & { action?: { command?: string } }

/**
 * TextWidget — duas personalidades:
 *
 * 1. Modo relógio: peça de declaração — hora mono gigante, dois-pontos piscando e
 *    a régua de 60 marcações (uma por segundo) embaixo. Precisão de instrumento.
 *
 * 2. Modo info: leitura de terminal — texto mono sobre superfície neutra com
 *    nameplate e fio hairline. Conteúdo vazio vira estado vazio explícito.
 */
export function TextWidget({ widget }: { widget: TextWidgetExtended }) {
  const command = widget.action?.command || ''
  const widgetId = widget.id || ''
  const widgetLabel = widget.label ?? ''
  const form = getWidgetForm(widget)

  const isTimeWidget =
    command === 'time.display' ||
    widgetId.includes('time') ||
    widgetLabel.toLowerCase().includes('horário') ||
    widgetLabel.toLowerCase().includes('hora')

  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    if (!isTimeWidget) return
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [isTimeWidget])

  const content = isTimeWidget
    ? now.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
    : widget.content

  // ── Relógio: peça de precisão ──────────────────────────────
  if (isTimeWidget) {
    const [hh, mm] = content.split(':')
    const blue = 'var(--text-accent, var(--accent))'
    const dateLong = now.toLocaleDateString('pt-BR', { weekday: 'long', day: '2-digit', month: 'long' })
    const seconds = now.getSeconds()

    return (
      <div
        className="widget-card border flex flex-col h-full relative"
        style={{
          background: 'var(--surface-1)',
          borderColor: 'rgba(255,255,255,0.07)',
          padding: form.single ? '8px 14px' : form.roomy ? '14px 18px 12px' : '10px 14px',
          overflow: 'hidden',
        }}
      >
        <Nameplate
          label={widgetTitle('text', widgetLabel)}
          meta="24H"
        />

        {/* Hora gigante — o widget mais "glance" de todos */}
        <div className="flex-1 flex items-center" style={{ justifyContent: form.wide ? 'flex-start' : 'center', minHeight: 0 }}>
          <div className="flex items-baseline">
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: P(form.single ? 44 : form.roomy ? 88 : 56),
                fontWeight: 600,
                color: 'var(--text-primary)',
                fontFeatureSettings: '"tnum"',
                letterSpacing: '-0.05em',
                lineHeight: 1,
              }}
            >
              {hh}
            </span>
            <span
              className="colon-blink"
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: P(form.single ? 38 : form.roomy ? 76 : 48),
                fontWeight: 300,
                color: blue,
                lineHeight: 1,
                margin: '0 1px',
              }}
            >
              :
            </span>
            <span
              style={{
                fontFamily: 'var(--font-mono)',
                fontSize: P(form.single ? 44 : form.roomy ? 88 : 56),
                fontWeight: 600,
                color: 'var(--text-primary)',
                fontFeatureSettings: '"tnum"',
                letterSpacing: '-0.05em',
                lineHeight: 1,
              }}
            >
              {mm}
            </span>
          </div>
          {form.single && widgetLabel && (
            <span style={{ marginLeft: 'auto', fontFamily: 'var(--font-sans)', fontSize: S(10), color: 'var(--text-disabled)', textTransform: 'capitalize' }}>
              {now.toLocaleDateString('pt-BR', { weekday: 'short' })}
            </span>
          )}
        </div>

        {!form.single && (
          <span
            style={{
              fontFamily: 'var(--font-sans)',
              fontSize: S(11),
              color: 'var(--text-disabled)',
              letterSpacing: '0.02em',
              textTransform: 'capitalize',
              marginBottom: form.roomy ? 10 : 6,
              flexShrink: 0,
            }}
          >
            {dateLong}
          </span>
        )}

        {/* Régua de 60 marcações — uma por segundo */}
        <CalibrationRail
          value={(seconds / 60) * 100}
          accent={blue}
          height={4}
          divisions={60}
          majorEvery={5}
        />
      </div>
    )
  }

  // ── Info: leitura de terminal ──────────────────────────────
  return (
    <div
      className="widget-card border flex flex-col h-full relative"
      style={{
        background: 'var(--surface-1)',
        borderColor: 'rgba(255,255,255,0.07)',
        padding: form.single ? '10px 14px' : form.roomy ? '16px 18px' : '14px 16px',
      }}
    >
      <Nameplate label={widgetTitle('text', widgetLabel)} rule={!form.single} />

      {content ? (
        <pre
          className="flex-1 leading-relaxed whitespace-pre-wrap nexus-scroll"
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: S(form.roomy ? 13 : 12),
            color: 'var(--text-secondary)',
            margin: 0,
            marginTop: form.single ? 4 : 10,
            overflow: 'auto',
            minHeight: 0,
          }}
        >
          {content}
        </pre>
      ) : (
        <div style={{ marginTop: 8, flex: 1, display: 'flex' }}>
          <WidgetEmpty title="Sem conteúdo" hint="Edite este texto no app" compact={form.single} />
        </div>
      )}
    </div>
  )
}
