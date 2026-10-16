import { useState } from 'react'
import { DEFAULT_WIDGET_SIZE, WIDGET_SIZE_DIMENSIONS } from 'shared-types'
import type { Widget, WidgetSize } from 'shared-types'
import { WidgetSizeMiniature } from '../widgets/DeviceMiniature'
import { WIDGET_SIZE_LABELS, type WidgetCatalogItem } from './widgetCatalog'
import type { SizePlans } from './useSizePlans'

interface WidgetDetailProps {
  item: WidgetCatalogItem
  deviceWidgets: Widget[]
  busy: boolean
  /** Simulação do Core por tamanho (só existe com o widget já no dispositivo). */
  plans?: SizePlans
  /** Mostra no palco o widget naquele tamanho (null = parar). Só vale com instância. */
  onPreviewSize?: (size: WidgetSize | null) => void
  onAdd: (item: WidgetCatalogItem, size: WidgetSize) => void
  onResize: (widget: Widget, size: WidgetSize) => void
  onShowInstance: (widgetId: string) => void
  onClose: () => void
}

/**
 * Detalhe de um widget da biblioteca, no painel do inspetor.
 *
 * Mostra o widget em todos os tamanhos ao mesmo tempo, cada um dentro da grade do
 * device e na mesma escala — dá para comparar o espaço que ocupam. Se ele já está no
 * dispositivo, cada tamanho usa o estado real da instância (tempo restante, faixa
 * tocando…) e passar o mouse mostra o painel inteiro com aquele tamanho; tamanhos que
 * o Core recusa (não cabem) aparecem marcados. Sem instância, usa o exemplo do catálogo.
 * A escolha do tamanho e a ação ficam juntas: adicionar, aplicar outro tamanho ou ir
 * até o widget.
 */
export function WidgetDetail({
  item,
  deviceWidgets,
  busy,
  plans = {},
  onPreviewSize,
  onAdd,
  onResize,
  onShowInstance,
  onClose,
}: WidgetDetailProps) {
  const instance = deviceWidgets.find(item.match)
  const defaultSize = DEFAULT_WIDGET_SIZE[item.preview.type] as WidgetSize
  const currentSize = (instance?.size ?? defaultSize) as WidgetSize
  const [selected, setSelected] = useState<WidgetSize>(currentSize)
  const source = instance ?? item.preview

  const action = !instance
    ? { label: 'Adicionar ao dispositivo', run: () => onAdd(item, selected) }
    : selected !== currentSize
      ? { label: `Aplicar tamanho ${WIDGET_SIZE_LABELS[selected].toLowerCase()}`, run: () => onResize(instance, selected) }
      : { label: 'Ver no painel', run: () => onShowInstance(instance.id) }

  return (
    <div className="widget-detail">
      <header className="widget-detail__header">
        <div>
          <h2>{item.name}</h2>
          <p>{item.description}</p>
        </div>
        <button type="button" className="widget-detail__close" onClick={onClose} aria-label="Fechar detalhes">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </header>

      <section aria-labelledby={`detail-sizes-${item.key}`}>
        <h3 id={`detail-sizes-${item.key}`}>Tamanhos</h3>
        <p className="widget-detail__hint">
          {instance
            ? 'Cada quadrado é a grade do dispositivo. Passe o mouse para ver o painel com aquele tamanho.'
            : 'Cada quadrado é a grade do dispositivo, na mesma escala: veja o espaço que cada tamanho ocupa.'}
        </p>

        <div className="widget-detail__sizes" role="radiogroup" aria-labelledby={`detail-sizes-${item.key}`}>
          {item.sizes.map(size => {
            const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
            const plan = instance ? plans[size] : undefined
            const blocked = plan?.status === 'blocked'
            const note = blocked
              ? 'não cabe'
              : instance
                ? (size === currentSize ? 'atual' : '')
                : (size === defaultSize ? 'padrão' : '')
            const preview = instance && onPreviewSize ? onPreviewSize : undefined
            return (
              <button
                key={size}
                type="button"
                role="radio"
                aria-checked={size === selected}
                aria-disabled={blocked || undefined}
                data-blocked={blocked || undefined}
                title={plan?.status === 'blocked' ? plan.message : undefined}
                className="widget-detail__size"
                onClick={() => { if (!blocked) setSelected(size) }}
                onMouseEnter={() => preview?.(size)}
                onMouseLeave={() => preview?.(null)}
                onFocus={() => preview?.(size)}
                onBlur={() => preview?.(null)}
              >
                <span className="widget-detail__preview" aria-hidden="true">
                  <WidgetSizeMiniature widget={source} size={size} blocked={blocked} />
                </span>
                <span className="widget-detail__label">
                  <strong>{WIDGET_SIZE_LABELS[size]}</strong>
                  <span>{cols}×{rows}{note && ` · ${note}`}</span>
                </span>
              </button>
            )
          })}
        </div>
      </section>

      <button type="button" className="nx-btn nx-btn--primary widget-detail__action" onClick={action.run} disabled={busy}>
        {busy ? 'Aguarde…' : action.label}
      </button>
    </div>
  )
}
