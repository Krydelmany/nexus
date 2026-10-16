import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ConfirmDialog } from './ConfirmDialog'
import { Dialog, DialogBody, DialogFooter, DialogHeader } from './Dialog'

describe('Dialog', () => {
  it('is a modal dialog labelled by its title', () => {
    const markup = renderToStaticMarkup(
      <Dialog labelledBy="t" width={640} onClose={vi.fn()}>
        <DialogHeader titleId="t" title="Revisar" eyebrow="Widget" onClose={vi.fn()} closeLabel="Fechar revisão" />
        <DialogBody>conteúdo</DialogBody>
        <DialogFooter>ações</DialogFooter>
      </Dialog>,
    )

    expect(markup).toContain('role="dialog"')
    expect(markup).toContain('aria-modal="true"')
    expect(markup).toContain('aria-labelledby="t"')
    expect(markup).toContain('id="t"')
    expect(markup).toContain('>Revisar</h2>')
    expect(markup).toContain('>Widget</span>')
    expect(markup).toContain('aria-label="Fechar revisão"')
    expect(markup).toContain('--nx-dialog-width:640px')
    // O painel é focável (fallback do foco inicial quando não há controle).
    expect(markup).toContain('tabindex="-1"')
  })

  it('supports the side-panel placement and caller CSS variables', () => {
    const markup = renderToStaticMarkup(
      <Dialog labelledBy="t" placement="end" className="extra" style={{ '--metrics-text': '#fff' } as React.CSSProperties} onClose={vi.fn()}>
        x
      </Dialog>,
    )

    expect(markup).toContain('data-placement="end"')
    expect(markup).toContain('class="nx-dialog extra"')
    expect(markup).toContain('--metrics-text:#fff')
  })

  it('disables the header close button while locked', () => {
    const markup = renderToStaticMarkup(
      <Dialog labelledBy="t" locked onClose={vi.fn()}>
        <DialogHeader titleId="t" title="Salvando" onClose={vi.fn()} closeDisabled />
      </Dialog>,
    )

    expect(markup).toMatch(/<button[^>]*disabled=""[^>]*aria-label="Fechar"|<button[^>]*aria-label="Fechar"[^>]*disabled=""/)
  })
})

describe('ConfirmDialog', () => {
  it('asks in-app, with a danger confirm and an alertdialog role', () => {
    const markup = renderToStaticMarkup(
      <ConfirmDialog
        tone="danger"
        title='Excluir o perfil "Ana"?'
        description="Isso não pode ser desfeito."
        confirmLabel="Excluir perfil"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    )

    expect(markup).toContain('role="alertdialog"')
    expect(markup).toContain('Excluir o perfil &quot;Ana&quot;?')
    expect(markup).toContain('Isso não pode ser desfeito.')
    expect(markup).toContain('nx-btn--danger')
    expect(markup).toContain('>Cancelar</button>')
    expect(markup).toContain('>Excluir perfil</button>')
  })

  it('locks both buttons while the action runs', () => {
    const markup = renderToStaticMarkup(
      <ConfirmDialog title="Excluir?" description="x" confirmLabel="Excluir" busy onConfirm={vi.fn()} onCancel={vi.fn()} />,
    )

    expect((markup.match(/disabled=""/g) ?? []).length).toBeGreaterThanOrEqual(3)
    expect(markup).toContain('Aguarde…')
  })
})
