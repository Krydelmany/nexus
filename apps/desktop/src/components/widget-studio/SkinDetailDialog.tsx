import { useCallback, useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { buildSkinSrcDoc, sampleMessage } from '../../utils/skinPreview'
import type { SkinMeta } from './widgetStudioState'

interface SkinDetailDialogProps {
  open: boolean
  skin: SkinMeta | null
  html: string | undefined
  error?: string
  onRetry: () => void
  onClose: () => void
  returnFocusRef: RefObject<HTMLButtonElement | null>
}

const TYPE_LABEL: Record<SkinMeta['widget_type'], string> = {
  media_player: 'Mídia',
  system_monitor: 'Monitor',
  button_grid: 'Deck',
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
  const dialogRef = useRef<HTMLElement>(null)
  const closeButtonRef = useRef<HTMLButtonElement>(null)

  const closeAndRestoreFocus = useCallback(() => {
    onClose()
    requestAnimationFrame(() => returnFocusRef.current?.focus())
  }, [onClose, returnFocusRef])

  useEffect(() => {
    if (!open) return

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        closeAndRestoreFocus()
        return
      }
      if (event.key !== 'Tab') return

      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(
        'button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      )
      if (!focusable || focusable.length === 0) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    const frame = requestAnimationFrame(() => closeButtonRef.current?.focus())
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      cancelAnimationFrame(frame)
    }
  }, [closeAndRestoreFocus, open])

  if (!open || !skin) return null

  return (
    <div
      className="skin-detail-backdrop"
      onMouseDown={event => {
        if (event.currentTarget === event.target) closeAndRestoreFocus()
      }}
    >
      <aside
        ref={dialogRef}
        className="skin-detail-dialog nexus-scroll"
        role="dialog"
        aria-modal="true"
        aria-labelledby="skin-detail-title"
      >
        <header className="skin-detail__header">
          <div>
            <span>{TYPE_LABEL[skin.widget_type]}</span>
            <h2 id="skin-detail-title">{skin.name}</h2>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            aria-label="Fechar detalhes"
            onClick={closeAndRestoreFocus}
          >
            ×
          </button>
        </header>

        {html ? (
          <SkinDetailPreview html={html} widgetType={skin.widget_type} />
        ) : error ? (
          <div className="skin-detail__loading" role="alert">
            <p>{error}</p>
            <button type="button" className="studio-button studio-button--quiet" onClick={onRetry}>Tentar novamente</button>
          </div>
        ) : (
          <p className="skin-detail__loading" role="status">Carregando preview…</p>
        )}

        <section className="skin-detail__description">
          <h3>Prompt da criação</h3>
          <p>
            {skin.description
              ?? 'Sem prompt registrado para esta skin. Skins antigas podem não ter essa informação.'}
          </p>
        </section>
      </aside>
    </div>
  )
}
