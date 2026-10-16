import { useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { buildSkinSrcDoc, sampleMessage } from '../../utils/skinPreview'
import { Dialog, DialogBody, DialogHeader } from '../shared/Dialog'
import { Skeleton, SkeletonRegion } from '../shared/Skeleton'
import { WIDGET_TYPE_LABELS } from './widgetCatalog'
import type { SkinMeta } from './widgetStudioState'
import './skin-detail.css'

interface SkinDetailDialogProps {
  open: boolean
  skin: SkinMeta | null
  html: string | undefined
  error?: string
  onRetry: () => void
  onClose: () => void
  returnFocusRef: RefObject<HTMLButtonElement | null>
}

function SkinDetailPreview({ html, widgetType }: { html: string; widgetType: SkinMeta['widget_type'] }) {
  const iframeRef = useRef<HTMLIFrameElement>(null)
  const [ready, setReady] = useState(false)
  const width = 760
  const height = widgetType === 'system_monitor' ? 380 : widgetType === 'button_grid' ? 320 : 280

  useEffect(() => {
    if (!ready) return
    const start = performance.now()
    const send = () => {
      iframeRef.current?.contentWindow?.postMessage(
        sampleMessage(widgetType, performance.now() - start),
        '*',
      )
    }
    send()
    const interval = setInterval(send, 500)
    return () => clearInterval(interval)
  }, [ready, widgetType])

  return (
    <div className="skin-detail__preview" style={{ aspectRatio: `${width} / ${height}` }}>
      <iframe
        ref={iframeRef}
        srcDoc={buildSkinSrcDoc(html, width, height)}
        onLoad={() => setReady(true)}
        sandbox="allow-scripts"
        width={width}
        height={height}
        title="Preview ampliado da skin"
      />
    </div>
  )
}

export function SkinDetailDialog({
  open,
  skin,
  html,
  error,
  onRetry,
  onClose,
  returnFocusRef,
}: SkinDetailDialogProps) {
  if (!open || !skin) return null

  return (
    <Dialog width={840} labelledBy="skin-detail-title" returnFocusRef={returnFocusRef} onClose={onClose}>
      <DialogHeader
        titleId="skin-detail-title"
        eyebrow={WIDGET_TYPE_LABELS[skin.widget_type]}
        title={skin.name}
        onClose={onClose}
        closeLabel="Fechar detalhes"
      />
      <DialogBody>
        <div className="skin-detail__content">
          {html ? (
            <SkinDetailPreview html={html} widgetType={skin.widget_type} />
          ) : error ? (
            <div className="skin-detail__loading" role="alert">
              <p>{error}</p>
              <button type="button" className="nx-btn" onClick={onRetry}>Tentar novamente</button>
            </div>
          ) : (
            <SkeletonRegion label="Carregando preview">
              <Skeleton width="100%" height="100%" radius={14} style={{ aspectRatio: '760 / 280' }} />
            </SkeletonRegion>
          )}

          <section className="skin-detail__description">
            <h3>Prompt da criação</h3>
            <p>
              {skin.description
                ?? 'Sem prompt registrado para esta skin. Skins antigas podem não ter essa informação.'}
            </p>
          </section>
        </div>
      </DialogBody>
    </Dialog>
  )
}
