import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { SkinSaveRowView } from './SkinSaveSection'

const noop = () => {}

function render(phase: 'unsaved' | 'naming' | 'saving', name = 'Skin Media Player', error: string | null = null) {
  return renderToStaticMarkup(
    <SkinSaveRowView
      widgetId="media_player_main"
      label="Media Player"
      phase={phase}
      name={name}
      error={error}
      onStart={noop}
      onCancel={noop}
      onNameChange={noop}
      onSubmit={noop}
    />,
  )
}

describe('salvar skin no painel direito', () => {
  it('destaca o nome do widget no aviso', () => {
    const markup = render('unsaved')

    expect(markup).toContain('<span class="skin-save__widget">Media Player</span> tem uma skin personalizada')
    expect(markup).toContain('Salvar skin')
    expect(markup).not.toContain('skin-save__form')
  })

  it('ao salvar, o aviso sai de cena e entra a caixa do nome', () => {
    const markup = render('naming')

    expect(markup).toContain('data-phase="naming"')
    // O aviso continua no DOM para encolher com animação, mas fora do alcance.
    expect(markup).toMatch(/class="skin-save__collapse" aria-hidden="true" inert=""/)
    expect(markup).toContain('Nome da skin de <span class="skin-save__widget">Media Player</span>')
    expect(markup).toContain('value="Skin Media Player"')
    expect(markup).toContain('17/60')
    expect(markup).toContain('Cancelar')
  })

  it('enquanto salva, trava a caixa e mostra o progresso', () => {
    const markup = render('saving')

    expect(markup).toContain('Salvando…')
    expect(markup).toMatch(/<input[^>]*disabled=""/)
  })

  it('mostra o erro sem perder o nome digitado', () => {
    const markup = render('naming', 'Terminal verde', 'Já existe uma skin com esse nome.')

    expect(markup).toContain('role="alert"')
    expect(markup).toContain('value="Terminal verde"')
  })
})
