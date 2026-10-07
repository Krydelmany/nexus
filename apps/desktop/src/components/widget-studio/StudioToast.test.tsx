import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { StudioToast } from './StudioToast'

afterEach(() => vi.restoreAllMocks())

describe('StudioToast', () => {
  it('announces the message and offers a way to dismiss it', () => {
    const onDismiss = vi.fn()
    const markup = renderToStaticMarkup(
      <StudioToast message={{ key: 1, kind: 'success', text: 'Relógio movido.' }} onDismiss={onDismiss} />,
    )

    expect(markup).toContain('role="status"')
    expect(markup).toContain('aria-live="polite"')
    expect(markup).toContain('data-kind="success"')
    expect(markup).toContain('Relógio movido.')
    expect(markup).toContain('aria-label="Fechar aviso"')
  })

  it('renders nothing without a message', () => {
    expect(renderToStaticMarkup(<StudioToast message={null} onDismiss={vi.fn()} />)).toBe('')
  })
})
